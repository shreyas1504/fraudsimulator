"""M4 experiment: calibration (Platt vs isotonic) and the three-way policy vs one threshold.

Pre-registration: docs/preregistration/m4-decision.md. Entry point:
``python experiments/m04_decision.py --seed 42`` (or ``make lab-m4``).

The model is the M3 leaderboard winner, read from ``results/lab/m3_leaderboard.json`` (its file
hash is part of this run's data hash) and refitted with M3's configuration and seed on the same
data and split; the validation PR-AUC is checked against the value M3 recorded.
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
from fraudlab.decision.costs import (
    APPROVE,
    DECLINE,
    STEP_UP,
    action_costs,
    cheapest,
    load_costs,
    realized_costs,
)
from fraudlab.decision.policy import best_single_threshold, search_three_way
from fraudlab.decision.sections import (
    load_pinned,
    real_part_fields,
    section_config,
    winner_train_rows,
)
from fraudlab.eval.bootstrap import average_precision, percentile_ci
from fraudlab.eval.leaderboard import derived_seed, time_split
from fraudlab.models.calibrate import (
    CALIBRATORS,
    brier,
    choose_calibrator,
    ece_equal_mass,
    make_calibrator,
    reliability_curve,
)
from fraudlab.models.zoo import MODEL_NAMES, make_detector

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m4_decision.yaml"
PREREG = "docs/preregistration/m4-decision.md"

LIMITATIONS = [
    "Costs (configs/lab/costs.yaml) are assumptions, not measured business values; the step-up "
    "catch rate s is an assumption about customer behaviour.",
    "Calibration and the policy search both use the validation split (as pre-registered); the "
    "calibrator is chosen by cross-fitted Brier score inside validation to limit the reuse.",
    "The step-up's effect is taken in expectation (a fraction s of stepped-up frauds is stopped), "
    "so realised costs are deterministic given the labels.",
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
    cfg = section_config(yaml.safe_load(Path(path or CONFIG_PATH).read_text()), "decision")
    return _merge(cfg, overrides or {})


def _resolve(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def _per10k(rows: np.ndarray) -> float:
    return 1e4 * float(np.mean(rows))


MAX_COUNT_CELLS = 100_000_000  # 800 MB of float64 resample counts


def _boot(rng: np.random.Generator, n: int, b: int) -> np.ndarray:
    """(b, n) resample count matrix, built in blocks to bound memory."""
    return np.vstack([np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(b)])


def _ci_per10k(rows: np.ndarray, counts: np.ndarray, alpha: float) -> tuple[float, float]:
    samples = 1e4 * (counts @ rows) / counts.sum(axis=1)
    return percentile_ci(samples, alpha)


def _boot_cis(
    rng: np.random.Generator,
    rows: list[np.ndarray],
    b: int,
    alpha: float,
    block: int | None = None,
) -> list[tuple[float, float]]:
    """``_ci_per10k`` of every row vector over the same ``b`` resamples as ``_boot``.

    When the (b, n) count matrix fits in ``MAX_COUNT_CELLS`` it is built whole, exactly as before
    (the simulator and ULB runs). Otherwise (PaySim's test split has 1.27M rows, about 10 GB) it is
    drawn in blocks of resamples: the same draws, with intervals equal up to float rounding."""
    n = len(rows[0])
    if block is None:
        block = b if b * n <= MAX_COUNT_CELLS else max(1, MAX_COUNT_CELLS // n)
    num = [[] for _ in rows]
    den = []
    done = 0
    while done < b:
        m = min(block, b - done)
        counts = _boot(rng, n, m).astype(float)
        den.append(counts.sum(axis=1))
        for i, r in enumerate(rows):
            num[i].append(counts @ r)
        done += m
    d = np.concatenate(den)
    return [percentile_ci(1e4 * np.concatenate(x) / d, alpha) for x in num]


def not_worse(cost: float, reference: float, cost_table: np.ndarray) -> bool:
    """``cost <= reference`` up to the rounding of the sums both are made of.

    Both are totals over the validation rows, accumulated in a different order, so they can differ
    by rounding that grows with the size of the cost table (PaySim: amounts up to 1e7, totals near
    1e10). The tolerance is 1e-12 of the table's absolute sum, and never below the earlier 1e-9.
    """
    tol = max(1e-9, 1e-12 * float(np.abs(cost_table).sum()))
    return bool(cost <= reference + tol)


def _efficient(points: list[dict[str, Any]]) -> None:
    for p in points:
        p["efficient"] = not any(
            q is not p
            and q["step_ups_per_10k"] <= p["step_ups_per_10k"]
            and q["cost_per_10k"] <= p["cost_per_10k"]
            and (
                q["step_ups_per_10k"] < p["step_ups_per_10k"]
                or q["cost_per_10k"] < p["cost_per_10k"]
            )
            for q in points
        )


def _evaluate(ds: Any, m3_entry: dict[str, Any], cfg: dict[str, Any], seed: int, k: int):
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
    y_va, y_te = ds.y[va], ds.y[te]
    a_va, a_te = ds.amount[va], ds.amount[te]
    val_ap = average_precision(y_va, s_va)
    m3_val = [t["val_pr_auc"] for t in win.get("search", []) if t["config"] == params]
    matches_m3 = None if not m3_val else bool(abs(m3_val[0] - val_ap) < 1e-9)

    ccfg = cfg["calibration"]
    calibration: dict[str, Any] = {}
    fitted = {}
    for name in CALIBRATORS:
        cal = make_calibrator(name).fit(s_va, y_va)
        fitted[name] = cal
        p = cal.transform(s_te)
        calibration[name] = {
            "brier": brier(y_te, p),
            "ece": ece_equal_mass(y_te, p, ccfg["ece_bins"]),
            "reliability": reliability_curve(y_te, p, ccfg["ece_bins"]),
        }
    chosen, cv_brier = choose_calibrator(s_va, y_va, ccfg["folds"], derived_seed(seed, 400 + k))
    cal = fitted[chosen]
    p_va, p_te = cal.transform(s_va), cal.transform(s_te)

    cost = load_costs(_resolve(cfg["costs_path"]))
    n_cand = int(cfg["three_way_candidates"])
    t_single, single_val = best_single_threshold(y_va, p_va, a_va, cost)
    pol, info = search_three_way(y_va, p_va, a_va, cost, t_single, n_cand, calibrator=cal)

    rows = {
        "best_single_threshold": realized_costs(
            np.where(p_te >= t_single, DECLINE, APPROVE), y_te, a_te, cost
        ),
        "three_way": realized_costs(pol.actions(s_te, a_te), y_te, a_te, cost),
        "approve_all": realized_costs(np.zeros(len(y_te), int), y_te, a_te, cost),
        "two_way_expected_cost": realized_costs(
            np.where((1 - p_te) * cost.decline_cost < p_te * a_te, DECLINE, APPROVE),
            y_te,
            a_te,
            cost,
        ),
    }
    acts_te = pol.actions(s_te, a_te)
    B = int(cfg["bootstrap"]["n_resamples"])
    alpha = float(cfg["bootstrap"]["alpha"])
    rng = np.random.default_rng(derived_seed(seed, 500 + k))
    saving_rows = rows["best_single_threshold"] - rows["three_way"]
    # Decomposition (not a pre-registered metric): how much of the saving the step-up arm adds on
    # top of an amount-aware approve/decline rule.
    step_rows = rows["two_way_expected_cost"] - rows["three_way"]

    # Sensitivity over c_f and s: re-choose both policies on validation, evaluate on test.
    sens = []
    sens_rows = []
    for cf in cfg["sensitivity"]["friction_cost"]:
        for s in cfg["sensitivity"]["step_up_catch_rate"]:
            c = load_costs(_resolve(cfg["costs_path"]), friction_cost=cf, step_up_catch_rate=s)
            t1, _ = best_single_threshold(y_va, p_va, a_va, c)
            pol_c, info_c = search_three_way(y_va, p_va, a_va, c, t1, n_cand, calibrator=cal)
            d = realized_costs(
                np.where(p_te >= t1, DECLINE, APPROVE), y_te, a_te, c
            ) - realized_costs(pol_c.actions(s_te, a_te), y_te, a_te, c)
            sens_rows.append(d)
            sens.append(
                {
                    "friction_cost": cf,
                    "step_up_catch_rate": s,
                    "saving_per_10k": _per10k(d),
                    "chosen_mode": info_c["chosen"],
                }
            )
    cis = _boot_cis(rng, [*rows.values(), saving_rows, step_rows, *sens_rows], B, alpha)
    policies = {}
    for (name, r), (lo, hi) in zip(rows.items(), cis, strict=False):
        policies[name] = {
            "cost_per_10k": {"value": _per10k(r), "ci_low": lo, "ci_high": hi, "n": len(r)}
        }
    (s_lo, s_hi), (t_lo, t_hi) = cis[len(rows)], cis[len(rows) + 1]
    for cell, (lo, hi) in zip(sens, cis[len(rows) + 2 :], strict=True):
        mode = cell.pop("chosen_mode")
        cell.update(
            {
                "ci_low": lo,
                "ci_high": hi,
                "ci_includes_zero": bool(lo <= 0 <= hi),
                "chosen_mode": mode,
            }
        )
    policies["three_way"].update(
        {
            "chosen_mode": info["chosen"],
            "policy": pol.describe(),
            "step_ups_per_10k": 1e4 * float(np.mean(acts_te == STEP_UP)),
            "declines_per_10k": 1e4 * float(np.mean(acts_te == DECLINE)),
        }
    )
    policies["best_single_threshold"]["threshold"] = t_single
    saving = {"value": _per10k(saving_rows), "ci_low": s_lo, "ci_high": s_hi, "n": len(saving_rows)}
    saving_step_up = {
        "value": _per10k(step_rows),
        "ci_low": t_lo,
        "ci_high": t_hi,
        "n": len(step_rows),
    }

    # Pareto: the expected-cost rule decided with a scaled friction cost, scored at default costs.
    pareto = [
        {
            "label": "best single threshold",
            "step_ups_per_10k": 0.0,
            "cost_per_10k": policies["best_single_threshold"]["cost_per_10k"]["value"],
        }
    ]
    for m in cfg["pareto"]["friction_multipliers"]:
        c = load_costs(_resolve(cfg["costs_path"]), friction_cost=cost.friction_cost * m)
        a = cheapest(p_te, a_te, c)
        pareto.append(
            {
                "label": f"expected cost, c_f x {m}",
                "step_ups_per_10k": 1e4 * float(np.mean(a == STEP_UP)),
                "cost_per_10k": _per10k(realized_costs(a, y_te, a_te, cost)),
            }
        )
    _efficient(pareto)

    th = cfg["thresholds"]
    criteria = {
        "reliability_error_le_0_02": {
            "calibrator": chosen,
            "ece": calibration[chosen]["ece"],
            "pass": bool(calibration[chosen]["ece"] <= th["ece_max"]),
        },
        "never_worse_on_validation": not_worse(
            info["validation_cost"], single_val, action_costs(y_va, a_va, cost)
        ),
        "saving_positive_ci": {
            "saving_per_10k": saving["value"],
            "ci_low": saving["ci_low"],
            "pass": bool(saving["ci_low"] > 0),
        },
        "property_tests": "tests/fraudlab/m4_decision/test_costs_and_policy.py",
        "sensitivity_all_cells_reported": len(sens)
        == len(cfg["sensitivity"]["friction_cost"]) * len(cfg["sensitivity"]["step_up_catch_rate"]),
    }
    return {
        "status": "ok",
        "data_kind": ds.data_kind,
        "model": model_name,
        "model_config": params,
        **real_part_fields(ds, cfg, len(tr), rule),
        "val_pr_auc": float(val_ap),
        "val_pr_auc_matches_m3": matches_m3,
        "test_rows": len(y_te),
        "test_frauds": int(y_te.sum()),
        "calibration": calibration,
        "chosen_calibrator": chosen,
        "cv_brier": cv_brier,
        "validation": {
            "single_threshold": t_single,
            "single_cost": single_val,
            "three_way_cost": info["validation_cost"],
            "search": info,
        },
        "policies": policies,
        "saving": saving,
        "saving_vs_two_way_expected_cost": saving_step_up,
        "sensitivity": sens,
        "pareto": pareto,
        "criteria": criteria,
    }


def run_m4(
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
    for k, name in enumerate(cfg["datasets"]):
        if m3.get(name, {}).get("status") != "ok":
            table[name] = {"status": "skipped", "message": f"skipped: {name} has no M3 winner"}
            say(f"{name}: {table[name]['message']}")
            continue
        ds, msg = load_pinned(name, cfg, seed)
        if ds is None:
            table[name] = {"status": "skipped", "message": msg}
            say(f"{name}: {msg}")
            continue
        table[name] = _evaluate(ds, m3[name], cfg, seed, k)
        data_paths += ds.data_paths
        kinds.add(ds.data_kind)
        say(f"{name}: saving per 10k {table[name]['saving']['value']:.2f}")

    metrics: dict[str, dict[str, Any]] = {}
    criteria: dict[str, Any] = {}
    for name, res in table.items():
        if res["status"] != "ok":
            continue
        criteria[name] = res["criteria"]
        metrics[f"{name}_saving_per_10k"] = {**res["saving"], "unit": "USD per 10,000 transactions"}
        for pol_name, pol in res["policies"].items():
            metrics[f"{name}_{pol_name}_cost_per_10k"] = {**pol["cost_per_10k"], "unit": "USD"}
        for cal_name, c in res["calibration"].items():
            metrics[f"{name}_{cal_name}_brier"] = {"value": c["brier"], "n": res["test_rows"]}
            metrics[f"{name}_{cal_name}_ece"] = {"value": c["ece"], "n": res["test_rows"]}
        metrics[f"{name}_saving_vs_two_way_expected_cost_per_10k"] = {
            **res["saving_vs_two_way_expected_cost"],
            "unit": "USD per 10,000 transactions",
        }
        metrics[f"{name}_chosen_calibrator"] = {"value": res["chosen_calibrator"]}
        metrics[f"{name}_step_ups_per_10k"] = {
            "value": res["policies"]["three_way"]["step_ups_per_10k"]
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
            plot_m4(out_json, out_figure)
    return env


def plot_m4(results_json: str | Path, out_path: str | Path) -> dict[str, Any]:
    """Reliability curves, saving heatmap and Pareto points, drawn from the results file only."""
    env = json.loads(Path(results_json).read_text())
    try:
        table = env["metrics"]["datasets"]["value"]
    except KeyError:
        raise ValueError(f"{results_json} has no M4 results") from None
    done = {k: v for k, v in table.items() if v.get("status") == "ok"}
    if not done:
        raise ValueError(f"{results_json} has no evaluated dataset")
    fig, axes = plt.subplots(len(done), 3, figsize=(14, 4.2 * len(done)), dpi=110, squeeze=False)
    plotted: dict[str, Any] = {}
    for row, (name, res) in zip(axes, done.items(), strict=True):
        ax = row[0]
        for cal, c in res["calibration"].items():
            xs = [b["mean_pred"] for b in c["reliability"]]
            ys = [b["frac_fraud"] for b in c["reliability"]]
            ax.plot(xs, ys, marker="o", label=f"{cal} (ECE {c['ece']:.4f})")
        hi = max(
            max(b["mean_pred"], b["frac_fraud"])
            for c in res["calibration"].values()
            for b in c["reliability"]
        )
        ax.plot([0, hi], [0, hi], color="#999999", ls="--", lw=1)
        ax.set_xlabel("mean predicted probability (equal-mass bins)")
        ax.set_ylabel("observed fraud rate")
        ax.set_title(f"{name}: reliability")
        ax.legend(fontsize=8)

        ax = row[1]
        cfs = sorted({c["friction_cost"] for c in res["sensitivity"]})
        ss = sorted({c["step_up_catch_rate"] for c in res["sensitivity"]})
        grid = np.full((len(ss), len(cfs)), np.nan)
        for c in res["sensitivity"]:
            i, j = ss.index(c["step_up_catch_rate"]), cfs.index(c["friction_cost"])
            grid[i, j] = c["saving_per_10k"]
            ax.text(
                j,
                i,
                f"{c['saving_per_10k']:.0f}" + ("*" if c["ci_includes_zero"] else ""),
                ha="center",
                va="center",
                fontsize=8,
            )
        im = ax.imshow(grid, origin="lower", cmap="viridis", aspect="auto")
        ax.set_xticks(range(len(cfs)), [str(v) for v in cfs])
        ax.set_yticks(range(len(ss)), [str(v) for v in ss])
        ax.set_xlabel("friction cost c_f")
        ax.set_ylabel("step-up catch rate s")
        ax.set_title("saving per 10k (USD; * = CI includes 0)")
        fig.colorbar(im, ax=ax)

        ax = row[2]
        pts = res["pareto"]
        ax.scatter(
            [p["step_ups_per_10k"] for p in pts],
            [p["cost_per_10k"] for p in pts],
            c=["#d62728" if p["efficient"] else "#7f7f7f" for p in pts],
        )
        ax.set_xlabel("step-ups per 10k")
        ax.set_ylabel("cost per 10k (USD)")
        ax.set_title("cost vs step-up volume (red = efficient)")
        plotted[name] = {"pareto": [(p["step_ups_per_10k"], p["cost_per_10k"]) for p in pts]}
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return plotted
