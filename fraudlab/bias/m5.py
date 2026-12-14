"""M5 experiment: naive vs IPW estimates of fraud rate and recall under a feedback loop.

Pre-registration: docs/preregistration/m5-selection-bias.md. Entry point:
``python experiments/m05_selection_bias.py --seed 42`` (or ``make lab-m5``).

Each repetition is a fresh lab simulator run (seeds 1000 to 1199). Every setting (default and
the sensitivity settings over q and the exploration rate) runs the feedback loop on the same
simulated events, then every estimator and its 500-resample bootstrap interval are computed
from the observed labels only and compared with the oracle truth. Repetitions run in worker
processes; results are collected in seed order, so the output does not depend on scheduling.
"""

from __future__ import annotations

import copy
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from contracts.results import build_envelope, write_results
from fraudlab.bias.feedback_loop import LoopSettings, run_feedback_loop
from fraudlab.bias.ipw import ESTIMATORS, TARGETS, bootstrap_cis, estimate, summarize, truth

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m5_selection_bias.yaml"
PREREG = "docs/preregistration/m5-selection-bias.md"

LIMITATIONS = [
    "Propensities are known exactly here (uniform exploration); real propensities are estimated, "
    "which adds error this simulation does not measure.",
    "One flagging model (logistic regression on the M3 simulator features) and one chargeback "
    "model (each unreviewed fraud surfaces with probability q by the next round) are used.",
    "The legacy model is trained on a fully labelled warm-up block (the first of 11 time blocks); "
    "a model that never saw full labels would start from a worse ranking.",
    "Under uniform exploration the review weights take two values (1 and 1/e), so clipping at "
    "the 99th percentile of the weights leaves them unchanged: ipw_clipped equals ipw here.",
    "Exploration at 1% costs reviewer time that is not priced here.",
    "Bootstrap intervals resample events independently; frauds in the simulator come in "
    "campaigns (bursts on one card or device), so events are not independent.",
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
    cfg = yaml.safe_load(Path(path or CONFIG_PATH).read_text())
    return _merge(cfg, overrides or {})


def _settings(cfg: dict[str, Any]) -> list[tuple[str, LoopSettings]]:
    base = dict(cfg["loop"])
    return [
        (name, LoopSettings(**{**base, **(over or {})})) for name, over in cfg["settings"].items()
    ]


def run_repetition(task: tuple[int, int, dict[str, Any]]) -> dict[str, Any]:
    """One simulator seed through every setting (module level so worker processes can run it)."""
    import warnings

    from fraudlab.eval.leaderboard import simulator_dataset

    warnings.filterwarnings("ignore", category=FutureWarning)
    master, rep_seed, cfg = task
    ds = simulator_dataset({**cfg["simulator"], "min_events": 0}, seed=rep_seed)
    out: dict[str, Any] = {"seed": rep_seed, "settings": {}}
    for si, (name, settings) in enumerate(_settings(cfg)):
        rng = np.random.default_rng([master, rep_seed, si])
        loop = run_feedback_loop(ds.X, ds.y, ds.time, settings, rng)
        obs = loop.observed
        out["settings"][name] = {
            "truth": truth(loop.y, obs.flagged),
            "estimate": estimate(obs, cfg["clip_percentile"]),
            "ci": bootstrap_cis(
                obs,
                int(cfg["bootstrap"]["n_resamples"]),
                rng,
                float(cfg["bootstrap"]["alpha"]),
                cfg["clip_percentile"],
            ),
            "diag": {
                "events": len(loop.y),
                "frauds": int(loop.y.sum()),
                "flagged_frauds": int(np.sum(obs.flagged & (obs.label == 1))),
                "explored": int(obs.explored.sum()),
                "explored_frauds": int(np.sum(obs.explored & (obs.label == 1))),
                "chargebacks": int(obs.chargeback.sum()),
            },
        }
    return out


def _run_all(cfg: dict[str, Any], seed: int) -> list[dict[str, Any]]:
    first = int(cfg["repetitions"]["first_seed"])
    tasks = [(seed, first + i, cfg) for i in range(int(cfg["repetitions"]["count"]))]
    workers = int(cfg.get("workers", 1))
    if workers <= 1:
        return [run_repetition(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        return list(pool.map(run_repetition, tasks, chunksize=1))


def _flat(entry: dict[str, Any], unit: str | None = None) -> dict[str, Any]:
    out = {k: v for k, v in entry.items() if v is not None}
    out.setdefault("value", None)
    if unit:
        out["unit"] = unit
    return out


def run_m5(
    cfg: dict[str, Any],
    seed: int = 42,
    out_json: str | Path | None = None,
    log: Any = None,
) -> dict[str, Any]:
    t0 = time.time()
    say = log or (lambda *_: None)
    reps = _run_all(cfg, seed)
    say(f"m5: {len(reps)} repetitions x {len(cfg['settings'])} settings done")

    table: dict[str, Any] = {}
    for si, (name, settings) in enumerate(_settings(cfg)):
        rows = [r["settings"][name] for r in reps]
        summary = summarize(
            rows,
            int(cfg["summary_bootstrap"]["n_resamples"]),
            np.random.default_rng([seed, 77, si]),
        )
        diag = {k: [r["diag"][k] for r in rows] for k in rows[0]["diag"]}
        table[name] = {
            "settings": {
                "explore_rate": settings.explore_rate,
                "chargeback_q": settings.chargeback_q,
                "flag_rate": settings.flag_rate,
                "rounds": settings.rounds,
            },
            "summary": summary,
            "mean_truth": {t: float(np.mean([r["truth"][t] for r in rows])) for t in TARGETS},
            "diagnostics": {
                **{f"mean_{k}": float(np.mean(v)) for k, v in diag.items()},
                "reps_with_zero_explored_frauds": int(
                    np.sum(np.array(diag["explored_frauds"]) == 0)
                ),
            },
        }

    th = cfg["thresholds"]
    d = table["default"]["summary"]
    naive_bias = d["fraud_rate"]["naive"]["rel_bias"]["value"]
    ipw_crit = {}
    for t in TARGETS:
        ipw = d[t]["ipw"]
        ipw_crit[t] = {
            "abs_rel_bias": abs(ipw["rel_bias"]["value"]),
            "coverage": ipw["coverage"]["value"],
            "pass": bool(
                abs(ipw["rel_bias"]["value"]) <= th["ipw_abs_bias"]
                and ipw["coverage"]["value"] >= th["ipw_coverage"]
            ),
        }
    criteria = {
        "naive_bias_below_minus_0_20": {
            "naive_rel_bias_fraud_rate": naive_bias,
            "pass": bool(naive_bias < th["naive_bias_max"]),
        },
        "ipw_unbiased_and_covered": ipw_crit,
        "variance_ratio_reported": all(
            "variance_ratio" in d[t][e] for t in TARGETS for e in ESTIMATORS
        ),
        "clipped_and_self_normalized_reported": all(
            e in d[t] for t in TARGETS for e in ("ipw_clipped", "ipw_self_normalized")
        ),
    }

    metrics: dict[str, dict[str, Any]] = {}
    for t in TARGETS:
        for e in ESTIMATORS:
            s = d[t][e]
            metrics[f"default_{t}_{e}_rel_bias"] = _flat(s["rel_bias"], "relative error")
            metrics[f"default_{t}_{e}_coverage"] = _flat(s["coverage"], "share of repetitions")
            metrics[f"default_{t}_{e}_variance_ratio"] = _flat(
                s["variance_ratio"], "variance / naive variance"
            )
    metrics["settings"] = {"value": table}
    metrics["repetitions"] = {"value": len(reps)}
    metrics["repetition_seeds"] = {"value": [reps[0]["seed"], reps[-1]["seed"]]}
    metrics["preregistered_criteria"] = {"value": criteria}

    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        # the worker count changes how fast the run goes, never what it computes
        config={k: v for k, v in cfg.items() if k != "workers"},
        data_paths=[],
        metrics=metrics,
        preregistration=PREREG,
        limitations=LIMITATIONS,
        runtime_seconds=time.time() - t0,
        data_kind="simulated",
    )
    if out_json is not None:
        write_results(out_json, env)
    return env
