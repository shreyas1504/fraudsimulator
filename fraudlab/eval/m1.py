"""M1 experiment: leaky vs honest PR-AUC, ablation by cause, bootstrap CIs, results envelope.

Pre-registration: docs/preregistration/m1-leaky-vs-honest.md. Entry point:
``python experiments/m01_leaky_vs_honest.py --seed 42``.
"""

from __future__ import annotations

import copy
import hashlib
import json
import time
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score

from contracts.results import build_envelope, write_results
from fraudlab.data.ulb import FEATURES, frame_hash, load_ulb, make_ulb_standin
from fraudlab.eval.ablation import run_ablation
from fraudlab.eval.bootstrap import bootstrap_ap, bootstrap_ap_diff
from fraudlab.eval.waterfall import plot_waterfall

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m1.yaml"
PREREG = "docs/preregistration/m1-leaky-vs-honest.md"
ABLATION_TOLERANCE = 1e-9

DEFAULT_CONFIG: dict[str, Any] = {
    "task": "m1-leaky-vs-honest",
    "experiment": "m1_leaky_vs_honest",
    "ulb_path": "data/raw/creditcard.csv",
    "ulb_task": "m1-real-ulb",
    "manifest_path": "data/manifest.json",
    "standin": {"n_rows": 284_807, "n_fraud": 492},
    "split": {
        "leaky_test_size": 0.3,
        "honest_fractions": [0.6, 0.2, 0.2],
        "random_val_fraction_of_train": 0.25,
    },
    "model": {"max_iter": 1000},
    "bootstrap": {"n_resamples": 1000, "alpha": 0.05, "stratified": True},
    "secondary_gbm": True,
}

LIMITATIONS_COMMON = [
    "The ablation order is fixed by the pre-registration; the attribution of inflation to causes "
    "is a descriptive decomposition along that order, not a causal estimate.",
    "PR-AUC does not depend on the decision threshold, so the 'threshold on validation' step "
    "moves PR-AUC only through the smaller training set it requires; its effect on recall and "
    "precision at the threshold is reported per step.",
    "In the random-split steps the validation rows are carved out of the 70% training part "
    "(test rows stay identical); the time-ordered step then switches to 60/20/20 by Time.",
    "The inflation CI uses independent bootstraps of the leaky (all rows) and honest (test rows) "
    "evaluation sets because the row sets differ.",
]
LIMITATIONS_SIMULATED = [
    "data_kind=simulated: synthetic stand-in with the ULB shape (fraudlab/data/ulb.py). Its "
    "fraud-tactic drift over time is a modelling assumption, so the size of the split effect "
    "here follows from that assumption and says nothing about real card fraud.",
]
LIMITATIONS_ULB = [
    "ULB covers two days only, so the time-ordered test split is short and holds few frauds.",
]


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
    """Defaults, then the YAML file (``configs/lab/m1.yaml`` unless given), then overrides."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    p = Path(path) if path else CONFIG_PATH
    if p.exists():
        cfg = _merge(cfg, yaml.safe_load(p.read_text()) or {})
    return _merge(cfg, overrides or {})


def derived_seed(seed: int, purpose: int) -> int:
    """A child seed derived from the master seed (one per purpose)."""
    return int(np.random.SeedSequence([seed, purpose]).generate_state(1)[0])


def _metric(value: Any, **extra: Any) -> dict[str, Any]:
    return {"value": value, **extra}


def _ci_metric(point: float, boot: Any, n: int, **extra: Any) -> dict[str, Any]:
    return _metric(float(point), ci_low=boot.ci_low, ci_high=boot.ci_high, n=n, **extra)


def _verify_pin(path: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    """The ULB file must match the sha256 pinned in data/manifest.json (decision D-3)."""
    mp = Path(cfg["manifest_path"])
    entry = json.loads((mp if mp.is_absolute() else ROOT / mp).read_text())["datasets"]["ulb"]
    pin = entry.get("sha256")
    if not pin:
        raise ValueError("ULB is not pinned in data/manifest.json: run download_data.py pin ulb")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != pin:
        raise ValueError(
            f"{path.name} does not match the sha256 pinned in data/manifest.json; "
            "re-download it (the experiment never runs on an unpinned file)"
        )
    return {
        "name": "ulb",
        "path": entry.get("file", DEFAULT_CONFIG["ulb_path"]),
        "sha256": pin,
        "matches_manifest": True,
    }


def run_m1(
    cfg: dict[str, Any],
    seed: int = 42,
    data: str = "standin",
    out_json: str | Path | None = None,
    out_figure: str | Path | None = None,
) -> dict[str, Any]:
    t0 = time.time()
    input_files: list[dict[str, Any]] | None = None
    if data == "standin":
        frame = make_ulb_standin(seed=seed, **cfg["standin"])
        data_kind, data_paths = "simulated", []
    elif data == "ulb":
        path = Path(cfg["ulb_path"])
        path = path if path.is_absolute() else ROOT / path
        frame = load_ulb(path)
        input_files = [_verify_pin(path, cfg)]
        data_kind, data_paths = "public_third_party", [path]
    else:
        raise ValueError(f"unknown data {data!r}: use 'standin' or 'ulb'")

    split = cfg["split"]
    ab = run_ablation(
        frame,
        seed=seed,
        test_size=split["leaky_test_size"],
        val_fraction_of_train=split["random_val_fraction_of_train"],
        fractions=split["honest_fractions"],
        max_iter=cfg["model"]["max_iter"],
    )
    leaky, honest = ab.leaky, ab.honest
    bs = cfg["bootstrap"]
    bkw = {"n_resamples": bs["n_resamples"], "alpha": bs["alpha"], "stratified": bs["stratified"]}
    leaky_b = bootstrap_ap(leaky.y_eval, leaky.scores_eval, seed=derived_seed(seed, 1), **bkw)
    honest_b = bootstrap_ap(honest.y_eval, honest.scores_eval, seed=derived_seed(seed, 2), **bkw)
    infl_b = bootstrap_ap_diff(
        leaky.y_eval,
        leaky.scores_eval,
        honest.y_eval,
        honest.scores_eval,
        seed=derived_seed(seed, 3),
        paired=False,
        **bkw,
    )

    y = frame["Class"]
    prior = float(y.loc[honest.fit_row_ids].mean())
    trivial = float(average_precision_score(honest.y_eval, np.full(honest.n_eval, prior)))

    ablation_sum = float(sum(s["delta"] for s in ab.steps))
    leak_rows = len(np.intersect1d(honest.fit_row_ids, honest.eval_row_ids))
    leak_rows += len(np.intersect1d(honest.threshold_row_ids, honest.eval_row_ids))
    scaler_ok = bool(
        np.array_equal(np.sort(honest.scaler_fit_row_ids), np.sort(honest.fit_row_ids))
    )
    inflation = float(ab.inflation)
    n_pos_test = int(honest.y_eval.sum())

    metrics: dict[str, dict[str, Any]] = {
        "leaky_pr_auc": _ci_metric(leaky.pr_auc, leaky_b, leaky.n_eval, unit="PR-AUC"),
        "honest_pr_auc": _ci_metric(
            honest.pr_auc, honest_b, honest.n_eval, unit="PR-AUC", baseline="leaky_pr_auc"
        ),
        "inflation_pr_auc": _ci_metric(
            inflation, infl_b, leaky.n_eval + honest.n_eval, unit="PR-AUC points"
        ),
        "inflation_ci_method": _metric(infl_b.method),
        "ablation": _metric(ab.steps),
        "ablation_sum_minus_inflation": _metric(ablation_sum - inflation),
        "trivial_prior_pr_auc": _metric(trivial, n=honest.n_eval, unit="PR-AUC"),
        "leaky_recall_at_threshold": _metric(leaky.recall, n=leaky.n_eval),
        "leaky_precision_at_threshold": _metric(leaky.precision, n=leaky.n_eval),
        "honest_recall_at_val_threshold": _metric(honest.recall, n=honest.n_eval),
        "honest_precision_at_val_threshold": _metric(honest.precision, n=honest.n_eval),
        "honest_val_threshold": _metric(honest.threshold),
        "test_rows_in_honest_fit": _metric(int(leak_rows)),
        "honest_scaler_fit_equals_train": _metric(scaler_ok),
        "honest_test_rows": _metric(honest.n_eval),
        "honest_test_frauds": _metric(n_pos_test),
        "rows": _metric(len(frame)),
        "frauds": _metric(int(y.sum())),
        "preregistered_criteria": _metric(
            {
                "inflation_at_least_0_10": inflation >= 0.10,
                "inflation_ci_low_above_0_05": infl_b.ci_low > 0.05,
                "ablation_sums_within_1e_9": abs(ablation_sum - inflation) <= ABLATION_TOLERANCE,
                "no_test_rows_in_fit_and_scaler_on_train": leak_rows == 0 and scaler_ok,
                "determinism": "checked by the task gate (two runs, same results hash)",
            }
        ),
    }
    if input_files is not None:
        metrics["input_files"] = _metric(input_files)
    if cfg.get("secondary_gbm"):
        gbm = HistGradientBoostingClassifier(random_state=seed)
        gbm.fit(frame.loc[honest.fit_row_ids, FEATURES], y.loc[honest.fit_row_ids])
        s = gbm.predict_proba(frame.loc[honest.eval_row_ids, FEATURES])[:, 1]
        metrics["honest_gbm_pr_auc"] = _metric(
            float(average_precision_score(honest.y_eval, s)),
            n=honest.n_eval,
            unit="PR-AUC",
            baseline="honest_pr_auc (secondary row, not part of the success threshold)",
        )

    limitations = LIMITATIONS_COMMON + (
        LIMITATIONS_SIMULATED if data_kind == "simulated" else LIMITATIONS_ULB
    )
    artifacts = [_rel(out_figure)] if out_figure else None
    env = build_envelope(
        task=cfg["task"] if data == "standin" else cfg["ulb_task"],
        experiment=cfg["experiment"],
        seed=seed,
        config={**cfg, "data": data},
        data_paths=data_paths,
        metrics=metrics,
        preregistration=PREREG,
        limitations=limitations,
        runtime_seconds=round(time.time() - t0, 3),
        data_kind=data_kind,
        artifacts=artifacts,
    )
    if data == "standin":
        # No input file: the data hash is the hash of the generated frame itself.
        env["provenance"]["data_hash"] = frame_hash(frame)
    if out_json:
        write_results(out_json, env)
        if out_figure:
            plot_waterfall(out_json, out_figure)
    return env


def _rel(p: str | Path) -> str:
    path = Path(p).resolve()
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(p)
