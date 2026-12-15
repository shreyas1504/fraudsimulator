"""M4 conformal experiment: false-alert control over 1,000 splits and the drift failure demo.

Pre-registration: docs/preregistration/m4-conformal.md. Entry point:
``python experiments/m04_conformal.py --seed 42`` (or ``make lab-m4-conformal``).

Scores come from the M3 leaderboard winner, refitted exactly as M4 does it (same configuration,
seed and split), so the validation PR-AUC is checked against the value M3 recorded. Legitimate
rows of the validation and test periods are pooled and split 50/50 at random, once per split seed.
"""

from __future__ import annotations

import copy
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
from fraudlab.decision.sections import (
    load_pinned,
    real_part_fields,
    section_config,
    winner_train_rows,
)
from fraudlab.eval.bootstrap import average_precision
from fraudlab.eval.leaderboard import derived_seed, time_split
from fraudlab.models.conformal import (
    conformal_threshold,
    false_alert_rate,
    logit_shift,
    run_splits,
    summarize_rates,
)
from fraudlab.models.zoo import MODEL_NAMES, make_detector

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m4_conformal.yaml"
PREREG = "docs/preregistration/m4-conformal.md"

LIMITATIONS = [
    "The guarantee needs exchangeability between calibration and test rows; the coverage "
    "experiment pools and shuffles rows, which real transaction streams over time do not allow "
    "(the drift demonstration and the time-ordered diagnostic show what happens without it).",
    "The guarantee is marginal over legitimate rows, not conditional on any subgroup.",
    "Drift is simulated as a shift of legitimate scores on the logit scale; real drift can "
    "change the shape of the distribution as well as its location.",
    "Simulator results do not transfer to real fraud rates or amounts.",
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
    cfg = section_config(yaml.safe_load(Path(path or CONFIG_PATH).read_text()), "conformal")
    return _merge(cfg, overrides or {})


def _resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def _key(x: float) -> str:
    return str(float(x))


def _scores(ds: Any, m3_entry: dict[str, Any], cfg: dict[str, Any], seed: int):
    tr, va, te = time_split(ds.time, cfg["split"])
    tr, rule = winner_train_rows(tr, ds.y, m3_entry)
    win = m3_entry["ranking"][0]
    model_name, params = win["model"], win["config"]
    det = make_detector(
        model_name, params, seed=derived_seed(seed, 200 + MODEL_NAMES.index(model_name))
    )
    det.fit(ds.X[tr], ds.y[tr])
    s_va = det.predict_proba(ds.X[va])[:, 1]
    s_te = det.predict_proba(ds.X[te])[:, 1]
    val_ap = average_precision(ds.y[va], s_va)
    m3_val = [t["val_pr_auc"] for t in win.get("search", []) if t["config"] == params]
    matches = None if not m3_val else bool(abs(m3_val[0] - val_ap) < 1e-9)
    extra = real_part_fields(ds, cfg, len(tr), rule)
    if extra:
        extra["model_config"] = params
    return model_name, s_va, s_te, ds.y[va], ds.y[te], val_ap, matches, extra


def _evaluate(ds: Any, m3_entry: dict[str, Any], cfg: dict[str, Any], seed: int):
    model_name, s_va, s_te, y_va, y_te, val_ap, matches, extra = _scores(ds, m3_entry, cfg, seed)
    legit = np.concatenate([s_va[y_va == 0], s_te[y_te == 0]])
    alphas = [float(a) for a in cfg["alphas"]]
    deltas = [float(d) for d in cfg["drift"]["deltas"]]
    sp = cfg["splits"]
    seeds = range(int(sp["first_seed"]), int(sp["first_seed"]) + int(sp["n"]))
    res = run_splits(legit, alphas, seeds, deltas)
    thr = cfg["thresholds"]

    per_alpha: dict[str, Any] = {}
    for a in alphas:
        conf = summarize_rates(res["conformal"][a], a, res["n_test"])
        drift = {}
        for d in deltas:
            r = res["drift"][a][d]
            m = float(np.mean(r))
            drift[_key(d)] = {
                "mean": m,
                "se": float(np.std(r, ddof=1) / np.sqrt(len(r))) if len(r) > 1 else 0.0,
                "ratio_to_alpha": m / a,
            }
        per_alpha[_key(a)] = {
            "conformal": conf,
            "naive": summarize_rates(res["naive"][a], a, res["n_test"]),
            "full_set": summarize_rates(res["full_set"][a], a, res["n_test"]),
            "drift": drift,
        }

    # Supplementary (not a criterion): calibrate on legitimate validation rows, test on the later
    # legitimate test period, in time order (no shuffling), plus a logit-shift of that test period.
    leg_va, leg_te = s_va[y_va == 0], s_te[y_te == 0]
    time_ordered = {}
    for a in alphas:
        t = conformal_threshold(leg_va, a)
        time_ordered[_key(a)] = {
            "false_alert_rate": false_alert_rate(leg_te, t),
            "n_cal": len(leg_va),
            "n_test": len(leg_te),
            "shifted": {
                _key(d): false_alert_rate(logit_shift(leg_te, leg_va, d), t) for d in deltas
            },
        }

    da, dd = float(cfg["drift"]["alpha"]), float(cfg["drift"]["criterion_delta"])
    drift_far = per_alpha[_key(da)]["drift"][_key(dd)]["mean"]
    criteria = {
        "mean_within_2se": {
            k: bool(v["conformal"]["mean"] <= float(k) + thr["mean_se"] * v["conformal"]["se"])
            for k, v in per_alpha.items()
        },
        "share_within_binomial": {
            k: bool(v["conformal"]["share_within_binomial_bound"] >= thr["share_min"])
            for k, v in per_alpha.items()
        },
        "drift_breaks": {
            "alpha": da,
            "delta": dd,
            "false_alert_rate": drift_far,
            "ratio_to_alpha": drift_far / da,
            "pass": bool(drift_far >= thr["drift_factor"] * da),
        },
    }
    return {
        "status": "ok",
        "model": model_name,
        **extra,
        "val_pr_auc": val_ap,
        "val_pr_auc_matches_m3": matches,
        "legit_rows": res["n"],
        "n_cal": res["n_cal"],
        "n_test": res["n_test"],
        "n_splits": res["n_splits"],
        "split_seeds": [int(sp["first_seed"]), int(sp["first_seed"]) + int(sp["n"]) - 1],
        "alphas": per_alpha,
        "time_ordered": time_ordered,
        "criteria": criteria,
    }


def run_conformal(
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
    m3 = json.loads(m3_path.read_text())["metrics"]["leaderboard"]["value"]

    table: dict[str, Any] = {}
    data_paths: list[Path] = [m3_path]
    kinds: set[str] = set()
    for name in cfg["datasets"]:
        if m3.get(name, {}).get("status") != "ok":
            table[name] = {"status": "skipped", "message": f"skipped: {name} has no M3 winner"}
            say(f"{name}: {table[name]['message']}")
            continue
        ds, msg = load_pinned(name, cfg, seed)
        if ds is None:
            table[name] = {"status": "skipped", "message": msg}
            say(f"{name}: {msg}")
            continue
        table[name] = _evaluate(ds, m3[name], cfg, seed)
        data_paths += ds.data_paths
        kinds.add(ds.data_kind)
        say(
            f"{name}: {table[name]['n_splits']} splits of {table[name]['legit_rows']} legitimate "
            f"rows; drift ratio {table[name]['criteria']['drift_breaks']['ratio_to_alpha']:.2f}"
        )

    metrics: dict[str, dict[str, Any]] = {}
    criteria: dict[str, Any] = {}
    for name, res in table.items():
        if res["status"] != "ok":
            continue
        criteria[name] = res["criteria"]
        for a, v in res["alphas"].items():
            c = v["conformal"]
            metrics[f"{name}_far_conformal_alpha_{a}"] = {
                "value": c["mean"],
                "n": c["n_splits"],
                "se": c["se"],
                "p95": c["p95"],
            }
            metrics[f"{name}_far_naive_alpha_{a}"] = {
                "value": v["naive"]["mean"],
                "n": v["naive"]["n_splits"],
            }
            metrics[f"{name}_far_full_set_alpha_{a}"] = {
                "value": v["full_set"]["mean"],
                "n": v["full_set"]["n_splits"],
            }
        d = res["criteria"]["drift_breaks"]
        metrics[f"{name}_drift_far_alpha_{_key(d['alpha'])}_delta_{_key(d['delta'])}"] = {
            "value": d["false_alert_rate"],
            "n": res["n_splits"],
        }
    metrics["datasets"] = {"value": table}
    metrics["preregistered_criteria"] = {"value": criteria}
    metrics = json.loads(json.dumps(metrics, default=float).replace("Infinity", '"inf"'))

    limitations = list(LIMITATIONS) + [
        f"{n} was not run: {r['message']}" for n, r in table.items() if r["status"] != "ok"
    ]
    data_kind = "mixed" if len(kinds) > 1 else (kinds.pop() if kinds else "simulated")
    artifacts = None
    if out_figure is not None:
        f = Path(out_figure)
        artifacts = [str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f)]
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
        artifacts=artifacts,
    )
    env = json.loads(json.dumps(env))
    if out_json is not None:
        write_results(out_json, env)
        if out_figure is not None:
            plot_conformal(out_json, out_figure)
    return env


def plot_conformal(results_json: str | Path, out_path: str | Path) -> dict[str, Any]:
    """Figure drawn only from the results JSON: false-alert rate per alpha, and drift."""
    env = json.loads(Path(results_json).read_text())
    table = env["metrics"]["datasets"]["value"]
    ok = {k: v for k, v in table.items() if v.get("status") == "ok"}
    fig, axes = plt.subplots(len(ok) or 1, 2, figsize=(10, 3.6 * max(len(ok), 1)), squeeze=False)
    for row, (name, res) in enumerate(ok.items()):
        ax = axes[row][0]
        alphas = list(res["alphas"])
        x = np.arange(len(alphas))
        for j, kind in enumerate(("conformal", "naive", "full_set")):
            means = [res["alphas"][a][kind]["mean"] for a in alphas]
            ax.bar(x + (j - 1) * 0.25, means, 0.25, label=kind.replace("_", " "))
        ax.scatter(x, [float(a) for a in alphas], marker="_", s=600, color="black", label="alpha")
        ax.set_xticks(x, [f"alpha {a}" for a in alphas])
        ax.set_ylabel("mean false-alert rate")
        ax.set_title(f"{name}: {res['n_splits']} random splits")
        ax.legend(fontsize=8)
        ax = axes[row][1]
        for a in alphas:
            dr = res["alphas"][a]["drift"]
            ds = [0.0] + [float(d) for d in dr]
            ax.plot(
                ds, [1.0] + [dr[d]["ratio_to_alpha"] for d in dr], marker="o", label=f"alpha {a}"
            )
        ax.axhline(2.0, ls="--", color="grey", lw=1)
        ax.set_xlabel("logit shift of legitimate scores (calibration sd)")
        ax.set_ylabel("false-alert rate / alpha")
        ax.set_title(f"{name}: drift breaks the guarantee")
        ax.legend(fontsize=8)
    fig.tight_layout()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return {"figure": str(out)}
