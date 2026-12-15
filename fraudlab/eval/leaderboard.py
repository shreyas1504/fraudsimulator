"""M3 cross-dataset leaderboard: five detectors ranked by PR-AUC, recall at 1% FPR and $ cost.

Pre-registration: docs/preregistration/m3-leaderboard.md. Entry point:
``python experiments/m03_leaderboard.py --seed 42``.

Per dataset (simulator always; ULB and PaySim when their files are present):

1. Time-ordered 60/20/20 split, no shuffling.
2. Each model draws the same budget of configurations from its search space, fits on train and
   keeps the configuration with the best validation PR-AUC. The test split is scored once.
3. Metrics on test: PR-AUC, recall at 1% FPR (threshold = the score above which at most 1% of
   legitimate test rows sit), and expected $ cost per 10,000 transactions of the best single
   approve/decline threshold chosen on validation for the same cost (approved fraud loses its
   amount, a declined good customer costs ``decline_cost``; the M4 baseline policy).
4. 1,000 stratified bootstrap resamples of the test rows, shared by every model (paired):
   percentile CIs, pairwise PR-AUC differences with two-sided bootstrap p-values Holm-corrected
   across all pairs of the dataset, and Kendall's tau between the full ranking and the ranking
   in each of the first 200 resamples.
"""

from __future__ import annotations

import copy
import itertools
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import yaml
from scipy.stats import kendalltau

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from contracts.detector import check_detector_contract
from contracts.results import build_envelope, write_results
from fraudlab.eval.bootstrap import (
    _SortedScores,
    average_precision,
    bootstrap_ap,
    percentile_ci,
    stratified_resample,
)
from fraudlab.models.zoo import MODEL_NAMES, PriorScorer, make_detector, sample_configs

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m3_leaderboard.yaml"
PREREG = "docs/preregistration/m3-leaderboard.md"
DATASETS = ("simulator", "ulb", "paysim")
BOOSTED = ("xgboost", "lightgbm")
METRICS = ("pr_auc", "recall_at_1pct_fpr", "cost_per_10k")

LIMITATIONS = [
    "The simulator ranking says little about real fraud: its attacks and features are modelling "
    "assumptions (see the simulator datasheet), so a model that fits them well need not transfer.",
    "Hyperparameter search is small (8 configurations per model) and equal across models; it "
    "favours models that are robust at their defaults.",
    "The chosen configuration is fitted on the training split only (not refitted on train plus "
    "validation), so validation can pick the threshold for the cost metric without leakage.",
    "Dollar cost uses the single approve/decline threshold chosen on validation with the "
    "assumed costs in configs/lab/costs.yaml; review and friction costs enter only in M4.",
    "Rank stability uses the first 200 of the 1,000 paired bootstrap resamples of the test rows; "
    "it measures sampling noise on a fixed test period, not stability across time periods.",
    "Isolation Forest is unsupervised and sees no labels except through configuration choice on "
    "validation PR-AUC.",
]
LIMITATIONS_ULB = [
    "ULB covers two days with 492 frauds, so its test split holds few frauds and wide intervals.",
]
LIMITATIONS_PAYSIM = [
    "PaySim is itself synthetic; its frauds empty the origin account, an artefact the balance "
    "features pick up, so PaySim scores overstate real-world separability.",
]


# --------------------------------------------------------------------------------------- config
def _merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(
    path: str | Path | None = None, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    cfg = yaml.safe_load(Path(path or CONFIG_PATH).read_text())
    return _merge(cfg, overrides or {})


def derived_seed(seed: int, purpose: int) -> int:
    return int(np.random.SeedSequence([seed, purpose]).generate_state(1)[0])


def _resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


# ------------------------------------------------------------------------------------- datasets
@dataclass
class Dataset:
    name: str
    X: np.ndarray
    y: np.ndarray
    time: np.ndarray
    amount: np.ndarray  # dollars
    feature_names: list[str]
    data_kind: str
    data_paths: list[Path] = field(default_factory=list)
    events_hash: str | None = None
    input_file: dict[str, Any] | None = None


def simulator_dataset(sim_cfg: dict[str, Any], seed: int = 42) -> Dataset:
    """The frozen simulator with point-in-time features (no label or scenario columns)."""
    from fraudlab.data.simulator import events_hash, load_config, simulate
    from fraudlab.features.offline_duckdb import offline_features

    sim = simulate(load_config(overrides=sim_cfg.get("overrides") or {}), seed=seed)
    n = len(sim.events)
    if n < int(sim_cfg.get("min_events", 0)):
        raise ValueError(
            f"simulator produced {n} events, fewer than the pre-registered {sim_cfg['min_events']}"
        )
    df = sim.frame()
    feats = offline_features(sim.events)
    ratio = np.array(
        [
            np.nan
            if (f := feats[e]) is None or f["amount_vs_card_median_30d"] is None
            else f["amount_vs_card_median_30d"]
            for e in df["event_id"]
        ],
        dtype=float,
    )

    def feat(name: str) -> np.ndarray:
        return np.array([(feats[e] or {}).get(name, 1) for e in df["event_id"]], dtype=float)

    # Card-history features use only the card's earlier events (rows are in arrival order).
    # No customer-profile table is used: the simulator's mule accounts have no profile, so a
    # profile feature would identify them by its absence rather than by their behaviour.
    seen = (df.groupby("card_id").cumcount() > 0).to_numpy()
    hour = (df["event_ts"].to_numpy(float) % 86400.0) / 3600.0

    def new_for_card(col: str) -> np.ndarray:
        return (seen & ~df.duplicated(["card_id", col]).to_numpy()).astype(float)

    cols: dict[str, np.ndarray] = {
        "log_amount": np.log1p(df["amount_cents"].to_numpy(float) / 100.0),
        "is_ecom": (df["channel"] == "ecom").to_numpy(float),
        "is_refund": (df["channel"] == "refund").to_numpy(float),
        "hour_sin": np.sin(2 * np.pi * hour / 24),
        "hour_cos": np.cos(2 * np.pi * hour / 24),
        "card_seen_before": seen.astype(float),
        "new_country_for_card": new_for_card("country"),
        "new_device_for_card": new_for_card("device_id"),
        "new_ip_for_card": new_for_card("ip"),
        "card_tx_count_1h": feat("card_tx_count_1h"),
        "card_tx_count_24h": feat("card_tx_count_24h"),
        "card_distinct_devices_24h": feat("card_distinct_devices_24h"),
        "amount_vs_card_median_30d": np.nan_to_num(ratio, nan=1.0),
        "has_card_history": (~np.isnan(ratio)).astype(float),
    }
    for mcc in sorted(sim.config["merchant_categories"]):
        cols[f"mcc_{mcc}"] = (df["merchant_category"].astype(str) == mcc).to_numpy(float)
    names = list(cols)
    return Dataset(
        name="simulator",
        X=np.column_stack([cols[c] for c in names]),
        y=df["is_fraud"].to_numpy(int),
        time=df["event_ts"].to_numpy(float),
        amount=df["amount_cents"].to_numpy(float) / 100.0,
        feature_names=names,
        data_kind="simulated",
        events_hash=events_hash(sim.events),
    )


def ulb_dataset(path: str | Path) -> Dataset:
    from fraudlab.data.ulb import FEATURES, load_ulb

    p = _resolve(path)
    frame = load_ulb(p)
    return Dataset(
        name="ulb",
        X=frame[FEATURES].to_numpy(float),
        y=frame["Class"].to_numpy(int),
        time=frame["Time"].to_numpy(float),
        amount=frame["Amount"].to_numpy(float),
        feature_names=list(FEATURES),
        data_kind="public_third_party",
        data_paths=[p],
    )


def paysim_dataset(path: str | Path) -> Dataset:
    from fraudlab.data.paysim import load_paysim, paysim_features

    p = _resolve(path)
    frame = load_paysim(p)
    X, names = paysim_features(frame)
    return Dataset(
        name="paysim",
        X=X,
        y=frame["isFraud"].to_numpy(int),
        time=frame["step"].to_numpy(float),
        amount=frame["amount"].to_numpy(float),
        feature_names=names,
        data_kind="public_third_party",
        data_paths=[p],
    )


def load_dataset(name: str, cfg: dict[str, Any], seed: int) -> tuple[Dataset | None, str]:
    """The dataset, or ``(None, message)`` when a public file is absent."""
    if name == "simulator":
        return simulator_dataset(cfg["simulator"], seed=seed), "ok"
    loader = {"ulb": ulb_dataset, "paysim": paysim_dataset}[name]
    try:
        ds = loader(cfg[f"{name}_path"])
    except FileNotFoundError as e:
        # repo-relative paths only: the message is written into a committed results file
        return None, "skipped: " + str(e).replace(f"{ROOT}/", "")
    if cfg.get("manifest_path"):
        from fraudlab.data.pins import verify_pin

        ds.input_file = verify_pin(ds.data_paths[0], name, _resolve(cfg["manifest_path"]))
    return ds, "ok"


def time_split(t: np.ndarray, fractions: tuple[float, float, float] | list[float]):
    """Row indices of a time-ordered train/validation/test split (stable for equal times)."""
    if not np.isclose(sum(fractions), 1.0):
        raise ValueError(f"split fractions {fractions} must sum to 1")
    order = np.argsort(np.asarray(t), kind="mergesort")
    n = len(order)
    a = round(fractions[0] * n)
    b = round((fractions[0] + fractions[1]) * n)
    return order[:a], order[a:b], order[b:]


# -------------------------------------------------------------------------------------- metrics
def recall_at_fpr(
    y: np.ndarray, s: np.ndarray, fpr: float = 0.01, weights: np.ndarray | None = None
) -> float:
    """Recall at the lowest threshold that flags at most ``fpr`` of the legitimate rows.

    Rows are flagged when their score is strictly above the threshold, so ties at the threshold
    never push the false-positive rate past the budget. ``weights`` are resample counts.
    """
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, dtype=float)
    w = np.ones(len(y)) if weights is None else np.asarray(weights, dtype=float)
    keep = w > 0
    y, s, w = y[keep], s[keep], w[keep]
    ls, lw = s[~y], w[~y]
    order = np.argsort(-ls, kind="mergesort")
    ls, lw = ls[order], lw[order]
    budget = np.floor(fpr * lw.sum() + 1e-9)
    if len(ls) == 0:
        threshold = -np.inf
    else:
        starts = np.r_[0, np.flatnonzero(np.diff(ls)) + 1]
        above = np.r_[0.0, np.cumsum(lw)][starts]  # legit weight strictly above each group
        threshold = ls[starts[np.searchsorted(above, budget, side="right") - 1]]
    fw = w[y]
    if fw.sum() <= 0:
        return float("nan")
    return float(np.sum(fw * (s[y] > threshold)) / fw.sum())


def decline_costs(
    y: np.ndarray, declined: np.ndarray, amount: np.ndarray, decline_cost: float
) -> np.ndarray:
    """Per-row realised cost: approved fraud loses its amount, a declined good row costs c_d."""
    y = np.asarray(y).astype(bool)
    declined = np.asarray(declined).astype(bool)
    return np.where(y & ~declined, amount, 0.0) + np.where(~y & declined, decline_cost, 0.0)


def choose_cost_threshold(
    y: np.ndarray, s: np.ndarray, amount: np.ndarray, decline_cost: float
) -> float:
    """Threshold ``t`` (decline when score >= t) minimising total cost; ``inf`` declines nothing."""
    y = np.asarray(y).astype(bool)
    s = np.asarray(s, dtype=float)
    amount = np.asarray(amount, dtype=float)
    order = np.argsort(-s, kind="mergesort")
    ss, yy, aa = s[order], y[order], amount[order]
    ends = np.r_[np.flatnonzero(np.diff(ss)), len(ss) - 1]  # decline rows [0, end] inclusive
    legit_declined = np.cumsum(~yy)[ends]
    fraud_caught = np.cumsum(np.where(yy, aa, 0.0))[ends]
    total_fraud = float(np.sum(aa[yy]))
    costs = np.r_[total_fraud, decline_cost * legit_declined + total_fraud - fraud_caught]
    best = int(np.argmin(costs))
    return float("inf") if best == 0 else float(ss[ends[best - 1]])


def holm(pvalues) -> np.ndarray:
    """Holm step-down adjusted p-values (family-wise error), in the input order."""
    p = np.asarray(pvalues, dtype=float)
    m = len(p)
    if m == 0:
        return p
    order = np.argsort(p, kind="mergesort")
    adj = np.maximum.accumulate(p[order] * (m - np.arange(m)))
    out = np.empty(m)
    out[order] = np.minimum(adj, 1.0)
    return out


def bootstrap_p_value(diffs: np.ndarray) -> float:
    """Two-sided bootstrap p-value for 'difference = 0', with the +1 correction."""
    d = np.asarray(diffs, dtype=float)
    b = len(d)
    lo = (1 + np.sum(d <= 0)) / (b + 1)
    hi = (1 + np.sum(d >= 0)) / (b + 1)
    return float(min(1.0, 2 * min(lo, hi)))


def kendall_stability(full: np.ndarray, resampled: np.ndarray) -> dict[str, float]:
    """Kendall's tau between the full-data ranking and each resample's ranking."""
    taus = np.array([kendalltau(full, row).statistic for row in np.atleast_2d(resampled)])
    taus = np.nan_to_num(taus, nan=0.0)
    return {
        "mean": float(taus.mean()),
        "p5": float(np.percentile(taus, 5)),
        "n": len(taus),
    }


def ci_coverage_check(
    trials: int,
    n: int,
    prevalence: float,
    shift: float,
    n_resamples: int,
    population: int,
    seed: int,
    alpha: float = 0.05,
) -> dict[str, Any]:
    """How often the stratified percentile bootstrap CI of PR-AUC covers a known value.

    Scores are N(0, 1) for legitimate rows and N(shift, 1) for frauds; each trial has fixed class
    counts (the stratified design the bootstrap assumes). The true PR-AUC is computed once on a
    population of ``population`` rows from the same distribution.
    """

    def draw(rng: np.random.Generator, size: int) -> tuple[np.ndarray, np.ndarray]:
        npos = round(size * prevalence)
        y = np.r_[np.ones(npos, int), np.zeros(size - npos, int)]
        return y, rng.normal(size=size) + shift * y

    truth = average_precision(*draw(np.random.default_rng(derived_seed(seed, 1)), population))
    rng = np.random.default_rng(derived_seed(seed, 2))
    covered = 0
    for i in range(trials):
        y, s = draw(rng, n)
        b = bootstrap_ap(
            y, s, n_resamples=n_resamples, seed=derived_seed(seed, 100 + i), alpha=alpha
        )
        covered += int(b.ci_low <= truth <= b.ci_high)
    return {"trials": trials, "covered": covered, "truth": float(truth), "n": n}


# ----------------------------------------------------------------------------------- evaluation
def _ci(point: float, samples: np.ndarray, alpha: float, n: int, unit: str) -> dict[str, Any]:
    lo, hi = percentile_ci(samples, alpha)
    return {"value": float(point), "ci_low": lo, "ci_high": hi, "n": int(n), "unit": unit}


def _contract_rows(y_train_idx: np.ndarray, y: np.ndarray, k: int) -> np.ndarray:
    head = y_train_idx[:k]
    pos = y_train_idx[y[y_train_idx] == 1][: max(1, k // 20)]
    return np.unique(np.r_[head, pos])


def _tune(name: str, ds: Dataset, tr: np.ndarray, va: np.ndarray, cfg: dict, seed: int, mi: int):
    configs = sample_configs(name, int(cfg["search"]["n_configs"]), derived_seed(seed, 100 + mi))
    trials, best = [], None
    for ci, params in enumerate(configs):
        det = make_detector(name, params, seed=derived_seed(seed, 200 + mi))
        det.fit(ds.X[tr], ds.y[tr])
        val_ap = average_precision(ds.y[va], det.predict_proba(ds.X[va])[:, 1])
        trials.append({"config": params, "val_pr_auc": float(val_ap)})
        if best is None or val_ap > best[0]:
            best = (val_ap, ci, det)
    assert best is not None
    return best[2], configs[best[1]], trials


def evaluate_dataset(ds: Dataset, cfg: dict[str, Any], seed: int, ds_index: int) -> dict[str, Any]:
    tr, va, te = time_split(ds.time, cfg["split"])
    train_before = len(tr)
    subsample = (cfg.get("train_subsample") or {}).get(ds.name)
    if subsample:  # amendment A1: training part only, after the split, same for every model
        from fraudlab.data.paysim import subsample_train

        tr = subsample_train(tr, ds.y, subsample["legit_per_fraud"], subsample["seed"])
    for part, idx in (("train", tr), ("validation", va), ("test", te)):
        if ds.y[idx].sum() == 0:
            raise ValueError(f"{ds.name}: the {part} split holds no frauds")
    costs = yaml.safe_load(_resolve(cfg["costs_path"]).read_text())
    c_d = float(costs["decline_cost"])
    fpr = float(cfg["recall_fpr"])
    alpha = float(cfg["bootstrap"]["alpha"])
    y_te, a_te = ds.y[te], ds.amount[te]
    k_contract = int(cfg["contract_check_rows"])

    models: dict[str, dict[str, Any]] = {}
    for mi, name in enumerate(MODEL_NAMES):
        det, params, trials = _tune(name, ds, tr, va, cfg, seed, mi)
        s_va = det.predict_proba(ds.X[va])[:, 1]
        s_te = det.predict_proba(ds.X[te])[:, 1]
        t_cost = choose_cost_threshold(ds.y[va], s_va, ds.amount[va], c_d)
        rows = _contract_rows(tr, ds.y, k_contract)
        try:
            check_detector_contract(
                make_detector(name, params, seed=derived_seed(seed, 300 + mi)),
                ds.X[rows],
                ds.y[rows],
            )
            contract_ok = True
        except AssertionError:  # pragma: no cover - reported, never expected
            contract_ok = False
        models[name] = {
            "params": params,
            "search": trials,
            "scores": s_te,
            "row_cost": decline_costs(y_te, s_te >= t_cost, a_te, c_d),
            "cost_threshold": t_cost,
            "contract_ok": contract_ok,
        }

    prior = PriorScorer().fit(ds.X[tr], ds.y[tr])
    prior_floor = average_precision(y_te, prior.predict_proba(ds.X[te])[:, 1])

    # Paired stratified bootstrap of the test rows, shared by every model.
    B = int(cfg["bootstrap"]["n_resamples"])
    rng = np.random.default_rng(derived_seed(seed, 1000 + ds_index))
    sorted_scores = {m: _SortedScores(y_te, models[m]["scores"]) for m in MODEL_NAMES}
    ap = np.empty((B, len(MODEL_NAMES)))
    rec = np.empty_like(ap)
    cost = np.empty_like(ap)
    n = len(y_te)
    for b in range(B):
        idx = (
            stratified_resample(y_te, rng)
            if cfg["bootstrap"]["stratified"]
            else rng.integers(0, n, n)
        )
        w = np.bincount(idx, minlength=n).astype(float)
        for j, m in enumerate(MODEL_NAMES):
            ap[b, j] = sorted_scores[m].ap(w)
            rec[b, j] = recall_at_fpr(y_te, models[m]["scores"], fpr, weights=w)
            cost[b, j] = 1e4 * np.sum(w * models[m]["row_cost"]) / w.sum()

    rows_out = []
    for j, m in enumerate(MODEL_NAMES):
        s_te = models[m]["scores"]
        rows_out.append(
            {
                "model": m,
                "pr_auc": _ci(sorted_scores[m].ap(), ap[:, j], alpha, n, "PR-AUC"),
                "recall_at_1pct_fpr": _ci(
                    recall_at_fpr(y_te, s_te, fpr), rec[:, j], alpha, n, "recall"
                ),
                "cost_per_10k": _ci(
                    1e4 * float(np.mean(models[m]["row_cost"])), cost[:, j], alpha, n, "USD"
                ),
                "cost_threshold": models[m]["cost_threshold"],
                "config": models[m]["params"],
                "search": models[m]["search"],
                "contract_ok": models[m]["contract_ok"],
            }
        )
    full_ap = np.array([r["pr_auc"]["value"] for r in rows_out])
    order = sorted(range(len(MODEL_NAMES)), key=lambda j: (-full_ap[j], j))
    ranking = []
    for rank, j in enumerate(order, start=1):
        ranking.append({"rank": rank, **rows_out[j]})

    pairs = list(itertools.combinations(range(len(MODEL_NAMES)), 2))
    diffs = [ap[:, i] - ap[:, j] for i, j in pairs]
    p_raw = [bootstrap_p_value(d) for d in diffs]
    p_adj = holm(p_raw)
    pairwise = []
    for (i, j), d, pr, pa in zip(pairs, diffs, p_raw, p_adj, strict=True):
        lo, hi = percentile_ci(d, alpha)
        pairwise.append(
            {
                "a": MODEL_NAMES[i],
                "b": MODEL_NAMES[j],
                "diff_pr_auc": float(full_ap[i] - full_ap[j]),
                "ci_low": lo,
                "ci_high": hi,
                "p_raw": pr,
                "p_holm": float(pa),
            }
        )

    n_rank = min(int(cfg["rank_stability"]["n_resamples"]), B)
    stability = kendall_stability(full_ap, ap[:n_rank])

    th = cfg["thresholds"]
    best_boost = max(BOOSTED, key=lambda m: (full_ap[MODEL_NAMES.index(m)], -MODEL_NAMES.index(m)))
    pair = next(p for p in pairwise if {p["a"], p["b"]} == {best_boost, "logreg"})
    gap = full_ap[MODEL_NAMES.index(best_boost)] - full_ap[MODEL_NAMES.index("logreg")]
    criteria = {
        "contract_pass": all(models[m]["contract_ok"] for m in MODEL_NAMES),
        "boost_beats_logreg": {
            "best_boosted": best_boost,
            "gap_pr_auc": float(gap),
            "p_holm": pair["p_holm"],
            "pass": bool(gap >= th["boost_margin"] and pair["p_holm"] < th["alpha"]),
        },
        "rank_stable": {
            "mean_tau": stability["mean"],
            "p5_tau": stability["p5"],
            "pass": bool(stability["mean"] >= th["mean_tau"]),
        },
        "isolation_forest_last": {
            "last": ranking[-1]["model"],
            "pass": ranking[-1]["model"] == "isolation_forest",
        },
    }
    out = {
        "status": "ok",
        "data_kind": ds.data_kind,
        "rows": len(ds.y),
        "frauds": int(ds.y.sum()),
        "split_rows": {"train": train_before, "validation": len(va), "test": len(te)},
        "test_frauds": int(y_te.sum()),
        "feature_names": ds.feature_names,
        "events_hash": ds.events_hash,
        "prior_floor_pr_auc": float(prior_floor),
        "ranking": ranking,
        "pairwise": pairwise,
        "rank_stability": {
            "mean_tau": stability["mean"],
            "p5_tau": stability["p5"],
            "n_resamples": stability["n"],
        },
        "criteria": criteria,
    }
    if "train_subsample" in cfg:  # the real-data run (m3-real-data) records the A1 rule per part
        out["train_rows_before_subsample"] = train_before
        out["train_rows"] = len(tr)
        out["trained_on_subsample"] = bool(subsample)
        out["train_subsample_rule"] = dict(subsample) if subsample else None
    if ds.input_file is not None:
        out["input_file"] = ds.input_file
    return out


def _jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.floating | float):
        v = float(x)
        return v if np.isfinite(v) else None if np.isnan(v) else ("inf" if v > 0 else "-inf")
    return x


def run_m3(
    cfg: dict[str, Any],
    seed: int = 42,
    out_json: str | Path | None = None,
    out_figure: str | Path | None = None,
    log: Any = None,
) -> dict[str, Any]:
    t0 = time.time()
    say = log or (lambda *_: None)
    table: dict[str, Any] = {}
    data_paths: list[Path] = []
    kinds: set[str] = set()
    for i, name in enumerate(cfg["datasets"]):
        ds, msg = load_dataset(name, cfg, seed)
        if ds is None:
            table[name] = {"status": "skipped", "message": msg}
            say(f"{name}: {msg}")
            continue
        say(f"{name}: {len(ds.y)} rows, {int(ds.y.sum())} frauds")
        table[name] = evaluate_dataset(ds, cfg, seed, i)
        data_paths += ds.data_paths
        kinds.add(ds.data_kind)

    cov_cfg = cfg["coverage_check"]
    coverage = ci_coverage_check(
        trials=int(cov_cfg["trials"]),
        n=int(cov_cfg["n"]),
        prevalence=float(cov_cfg["prevalence"]),
        shift=float(cov_cfg["shift"]),
        n_resamples=int(cov_cfg["n_resamples"]),
        population=int(cov_cfg["population"]),
        seed=derived_seed(seed, 9000),
    )
    holm_ok = bool(np.allclose(holm([0.01, 0.04, 0.03, 0.005]), [0.03, 0.06, 0.06, 0.02]))
    th = cfg["thresholds"]

    metrics: dict[str, dict[str, Any]] = {}
    criteria: dict[str, Any] = {
        "global": {
            "coverage": {
                "covered": coverage["covered"],
                "trials": coverage["trials"],
                "pass": coverage["covered"] >= int(th["coverage_min"]),
            },
            "holm_hand_example": holm_ok,
        }
    }
    for name, res in table.items():
        if res["status"] != "ok":
            continue
        criteria[name] = res["criteria"]
        for r in res["ranking"]:
            for key in METRICS:
                metrics[f"{name}_{r['model']}_{key}"] = dict(r[key])
        metrics[f"{name}_prior_floor_pr_auc"] = {
            "value": res["prior_floor_pr_auc"],
            "n": res["split_rows"]["test"],
            "unit": "PR-AUC",
        }
        metrics[f"{name}_rank_stability_mean_tau"] = {
            "value": res["rank_stability"]["mean_tau"],
            "n": res["rank_stability"]["n_resamples"],
        }
        metrics[f"{name}_winner"] = {"value": res["ranking"][0]["model"]}
    metrics["leaderboard"] = {"value": table}
    metrics["bootstrap_ci_coverage"] = {
        "value": coverage["covered"],
        "n": coverage["trials"],
        "unit": "trials covering the known PR-AUC",
    }
    metrics["preregistered_criteria"] = {"value": criteria}
    metrics = _jsonable(metrics)

    limitations = list(LIMITATIONS)
    if table.get("ulb", {}).get("status") == "ok":
        limitations += LIMITATIONS_ULB
    if table.get("paysim", {}).get("status") == "ok":
        limitations += LIMITATIONS_PAYSIM
    for name, res in table.items():
        if res["status"] == "skipped":
            limitations.append(f"{name} was not run: {res['message']}")
    data_kind = "mixed" if len(kinds) > 1 else (kinds.pop() if kinds else "simulated")
    artifacts = []
    if out_figure is not None:
        artifacts.append(
            str(Path(out_figure).relative_to(ROOT))
            if Path(out_figure).is_relative_to(ROOT)
            else str(out_figure)
        )
    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        config=cfg,
        data_paths=data_paths,
        metrics=metrics,
        preregistration=PREREG,
        limitations=limitations,
        runtime_seconds=time.time() - t0,
        data_kind=data_kind,
        artifacts=artifacts or None,
    )
    env = json.loads(json.dumps(env))
    if out_json is not None:
        write_results(out_json, env)
        if out_figure is not None:
            plot_leaderboard(out_json, out_figure)
    return env


# --------------------------------------------------------------------------------------- figure
def plot_leaderboard(results_json: str | Path, out_path: str | Path) -> dict[str, Any]:
    """Read only ``results_json`` and draw PR-AUC with 95% CIs per dataset; returns the values."""
    env = json.loads(Path(results_json).read_text())
    try:
        table = env["metrics"]["leaderboard"]["value"]
    except KeyError:
        raise ValueError(f"{results_json} has no M3 leaderboard") from None
    done = {k: v for k, v in table.items() if v.get("status") == "ok"}
    if not done:
        raise ValueError(f"{results_json} has no evaluated dataset")
    fig, axes = plt.subplots(1, len(done), figsize=(4.6 * len(done), 3.6), dpi=120, squeeze=False)
    plotted: dict[str, Any] = {}
    for ax, (name, res) in zip(axes[0], done.items(), strict=True):
        rows = res["ranking"]
        vals = [r["pr_auc"]["value"] for r in rows]
        lo = [r["pr_auc"]["value"] - r["pr_auc"]["ci_low"] for r in rows]
        hi = [r["pr_auc"]["ci_high"] - r["pr_auc"]["value"] for r in rows]
        y = np.arange(len(rows))[::-1]
        ax.barh(y, vals, xerr=[lo, hi], color="#4c78a8", ecolor="#333333", capsize=3)
        ax.set_yticks(y, [r["model"] for r in rows])
        ax.axvline(res["prior_floor_pr_auc"], color="#999999", ls="--", lw=1)
        ax.set_xlim(0, 1)
        ax.set_xlabel("test PR-AUC (95% CI); dashed = prior floor")
        ax.set_title(f"{name} ({res['data_kind']})")
        plotted[name] = [(r["model"], r["pr_auc"]["value"]) for r in rows]
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return plotted
