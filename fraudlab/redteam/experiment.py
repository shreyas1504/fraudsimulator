"""M6 experiment: evasion vs query budget, adversarial retraining and its clean-accuracy cost.

Pre-registration: docs/preregistration/m6-redteam.md. Entry point:
``python experiments/m06_redteam.py --seed 42`` (or ``make lab-m6-redteam``).

The model is the M3 winner, refitted exactly as M4 does (same configuration, seed and split). The
attack is reported on ``n_test_frauds`` fraudulent test transactions sampled once with
``sample_seed``. Evasion counts a transaction the model flagged before the attack and the attacker
turned into an unflagged one within the budget (rows already missed are not "turned").
"""

from __future__ import annotations

import copy
import itertools
import json
import time
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from contracts.results import build_envelope, write_results
from fraudlab.eval.bootstrap import average_precision, percentile_ci
from fraudlab.eval.leaderboard import derived_seed, load_dataset, time_split
from fraudlab.models.zoo import MODEL_NAMES, make_detector
from fraudlab.redteam.attack import (
    AttackResult,
    attack,
    evaded_within,
    summary,
    threshold_at_fpr,
)
from fraudlab.redteam.constraints import Constraints, FeatureLayout

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m6_redteam.yaml"
PREREG = "docs/preregistration/m6-redteam.md"

LIMITATIONS = [
    "A search attacker on simulated data: a real adversary can change features this one cannot "
    "(device, IP, account age) and can adapt to retraining.",
    "Evasion is measured against a fixed threshold that flags 1% of legitimate validation rows.",
    "The merchant-category neighbour map is an assumption (configs/lab/m6_redteam.yaml).",
    "Split parts update velocity counts and first-seen flags; for a card with history the "
    "30-day median used by the amount ratio is not recomputed to include the earlier parts.",
    "The attacker sees model scores (score-based black box); a label-only attacker would need "
    "more queries.",
]

ARMS = ("undefended_search", "undefended_random", "retrained_search", "retrained_random")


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


def _resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def _constraints(cfg: dict[str, Any]) -> Constraints:
    c = cfg["constraints"]
    return Constraints(
        amount_rel=float(c["amount_rel"]),
        max_hour_shift=float(c["max_hour_shift"]),
        max_parts=int(c["max_parts"]),
        neighbours={str(k): [str(x) for x in v] for k, v in c["neighbours"].items()},
    )


def _scorer(det: Any):
    return lambda R: det.predict_proba(R)[:, 1]


def _curve(
    ind: dict[int, np.ndarray], idx: np.ndarray, alpha: float
) -> dict[str, dict[str, float]]:
    out = {}
    for q, v in ind.items():
        boot = v[idx].mean(axis=1)
        lo, hi = percentile_ci(boot, alpha)
        out[str(q)] = {"value": float(v.mean()), "ci_low": float(lo), "ci_high": float(hi)}
    return out


def run_redteam(
    cfg: dict[str, Any],
    seed: int = 42,
    out_json: str | Path | None = None,
    out_figure: str | Path | None = None,
    log: Any = None,
) -> dict[str, Any]:
    t0 = time.time()
    say = log or (lambda *_: None)
    m3_path = _resolve(cfg["m3_results"])
    if not m3_path.exists():
        raise FileNotFoundError(f"{m3_path} not found: run the m3 leaderboard first (make lab-m3)")
    m3 = json.loads(m3_path.read_text())["metrics"]["leaderboard"]["value"]["simulator"]
    ds, msg = load_dataset("simulator", cfg, seed)
    if ds is None:  # pragma: no cover - the simulator is always available
        raise RuntimeError(msg)

    tr, va, te = time_split(ds.time, cfg["split"])
    win = m3["ranking"][0]
    model_name, params = win["model"], win["config"]
    model_seed = derived_seed(seed, 200 + MODEL_NAMES.index(model_name))
    det = make_detector(model_name, params, seed=model_seed)
    det.fit(ds.X[tr], ds.y[tr])
    s_va = det.predict_proba(ds.X[va])[:, 1]
    s_te = det.predict_proba(ds.X[te])[:, 1]
    y_va, y_te = ds.y[va], ds.y[te]
    thr = threshold_at_fpr(s_va[y_va == 0], float(cfg["recall_fpr"]))
    clean_ap = average_precision(y_te, s_te)

    layout = FeatureLayout.from_names(ds.feature_names)
    cons = _constraints(cfg)
    a = cfg["attack"]
    budgets = [int(q) for q in a["budgets"]]
    qmax = max(budgets)
    knobs = {k: float(a[k]) for k in ("p_random", "step_f", "step_h", "p_switch")}

    fraud_te = np.flatnonzero(y_te == 1)
    pick = np.random.default_rng(int(a["sample_seed"])).choice(
        len(fraud_te), size=min(int(a["n_test_frauds"]), len(fraud_te)), replace=False
    )
    X_att = ds.X[te][fraud_te[np.sort(pick)]]
    say(f"m6: {model_name}, threshold {thr:.4g}, attacking {len(X_att)} test frauds")

    results: dict[str, AttackResult] = {
        "undefended_search": attack(
            _scorer(det), X_att, thr, layout, cons, qmax, derived_seed(seed, 600), "search", **knobs
        ),
        "undefended_random": attack(
            _scorer(det), X_att, thr, layout, cons, qmax, derived_seed(seed, 601), "random", **knobs
        ),
    }

    # Collect evasions on the training and validation periods only, then retrain.
    trva = np.r_[tr, va]  # row indices of the training and validation periods
    fr = trva[ds.y[trva] == 1]
    rng = np.random.default_rng(derived_seed(seed, 602))
    coll = np.sort(rng.choice(fr, size=min(int(a["n_collect"]), len(fr)), replace=False))
    collected = attack(
        _scorer(det),
        ds.X[coll],
        thr,
        layout,
        cons,
        qmax,
        derived_seed(seed, 603),
        "search",
        **knobs,
    )
    X_aug = np.vstack([ds.X[tr], collected.evasive_rows])
    y_aug = np.r_[ds.y[tr], np.ones(len(collected.evasive_rows), dtype=int)]
    det2 = make_detector(model_name, params, seed=model_seed)
    det2.fit(X_aug, y_aug)
    s_va2 = det2.predict_proba(ds.X[va])[:, 1]
    thr2 = threshold_at_fpr(s_va2[y_va == 0], float(cfg["recall_fpr"]))
    retrained_ap = average_precision(y_te, det2.predict_proba(ds.X[te])[:, 1])
    results["retrained_search"] = attack(
        _scorer(det2), X_att, thr2, layout, cons, qmax, derived_seed(seed, 604), "search", **knobs
    )
    results["retrained_random"] = attack(
        _scorer(det2), X_att, thr2, layout, cons, qmax, derived_seed(seed, 605), "random", **knobs
    )

    b = cfg["bootstrap"]
    n = len(X_att)
    idx = np.random.default_rng(derived_seed(seed, 700)).integers(0, n, (int(b["n_resamples"]), n))
    alpha = float(b["alpha"])
    ind = {
        arm: {q: evaded_within(r, q).astype(float) for q in budgets} for arm, r in results.items()
    }
    curves = {arm: _curve(ind[arm], idx, alpha) for arm in ARMS}
    diff = ind["undefended_search"][qmax] - ind["retrained_search"][qmax]
    lo, hi = percentile_ci(diff[idx].mean(axis=1), alpha)
    reduction = {"value": float(diff.mean()), "ci_low": float(lo), "ci_high": float(hi)}

    t = cfg["thresholds"]
    violations = sum(r.violations for r in results.values()) + collected.violations
    nondec = {}
    for arm in ARMS:
        v = [curves[arm][str(q)]["value"] for q in sorted(budgets)]
        nondec[arm] = bool(all(x <= y for x, y in itertools.pairwise(v)))
    ev_max = curves["undefended_search"][str(qmax)]["value"]
    loss = clean_ap - retrained_ap
    criteria = {
        "constraints_hold": {
            "pass": violations == 0,
            "violations_in_run": int(violations),
            "property_test": "tests/fraudlab/m6_redteam/test_attack.py::"
            "test_attacker_never_violates_a_constraint_or_the_budget",
        },
        "non_decreasing": {"pass": all(nondec.values()), "per_arm": nondec},
        "undefended_evasion_at_max": {
            "budget": qmax,
            "value": ev_max,
            "pass": bool(ev_max >= t["min_evasion_at_max"]),
        },
        "retraining": {
            "budget": qmax,
            "reduction": reduction["value"],
            "pr_auc_loss": loss,
            "pass": bool(
                reduction["value"] >= t["min_reduction_at_max"] and loss <= t["max_pr_auc_loss"]
            ),
        },
    }
    red = {
        "model": model_name,
        "threshold": thr,
        "retrained_threshold": thr2,
        "n_test_frauds": n,
        "budgets": budgets,
        "curves": curves,
        "attacks": {arm: summary(r) for arm, r in results.items()},
        "retraining": {
            "collected_from": len(coll),
            "evasions_added": len(collected.evasive_rows),
            "collection": summary(collected),
            "clean_pr_auc_before": clean_ap,
            "clean_pr_auc_after": retrained_ap,
            "clean_pr_auc_change": retrained_ap - clean_ap,
            "evasion_reduction_at_max": reduction,
        },
        "criteria": criteria,
    }
    metrics: dict[str, dict[str, Any]] = {"redteam": {"value": red}}
    for arm in ARMS:
        for q, c in curves[arm].items():
            metrics[f"evasion_{arm}_q{q}"] = {**c, "n": n}
    metrics["evasion_reduction_at_max"] = {**reduction, "n": n}
    metrics["clean_pr_auc_change"] = {"value": retrained_ap - clean_ap}
    metrics["preregistered_criteria"] = {"value": criteria}
    metrics = json.loads(json.dumps(metrics, default=float))
    say(
        f"m6: evasion at Q={qmax} undefended {ev_max:.3f}, retrained "
        f"{curves['retrained_search'][str(qmax)]['value']:.3f}, PR-AUC change {retrained_ap - clean_ap:+.4f}"
    )

    limitations = list(LIMITATIONS)
    if n < int(a["n_test_frauds"]):
        limitations.append(
            f"Deviation from the pre-registration: the test period holds only {n} fraudulent "
            f"transactions, fewer than the {int(a['n_test_frauds'])} planned, so all {n} were "
            "attacked and the confidence intervals are wider than planned."
        )
    artifacts = None
    if out_figure is not None:
        f = Path(out_figure)
        artifacts = [str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f)]
    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        config=cfg,
        data_paths=[m3_path, *ds.data_paths],
        metrics=metrics,
        preregistration=PREREG,
        limitations=limitations,
        runtime_seconds=time.time() - t0,
        data_kind=ds.data_kind,
        artifacts=artifacts,
    )
    env = json.loads(json.dumps(env))
    if out_json is not None:
        write_results(out_json, env)
        if out_figure is not None:
            plot_redteam(out_json, out_figure)
    return env


def plot_redteam(results_json: str | Path, out_path: str | Path) -> dict[str, Any]:
    """Figure drawn only from the results JSON: evasion vs query budget for the four arms."""
    env = json.loads(Path(results_json).read_text())
    red = env["metrics"]["redteam"]["value"]
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    for arm in ARMS:
        c = red["curves"][arm]
        qs = sorted(c, key=int)
        x = [int(q) for q in qs]
        ax.plot(x, [c[q]["value"] for q in qs], marker="o", label=arm.replace("_", ", "))
        ax.fill_between(x, [c[q]["ci_low"] for q in qs], [c[q]["ci_high"] for q in qs], alpha=0.15)
    ax.set_xscale("log")
    ax.set_xlabel("query budget")
    ax.set_ylabel("evasion rate (share of sampled test frauds)")
    ax.set_title(f"M6 red-team vs {red['model']} (n = {red['n_test_frauds']})")
    ax.legend(fontsize=8)
    fig.tight_layout()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return {"figure": str(out)}
