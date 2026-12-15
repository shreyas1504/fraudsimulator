"""M5 queue experiment: FIFO vs probability vs expected-loss ordering, staffing curve, validity.

Pre-registration: docs/preregistration/m5-queue.md. Entry point:
``python experiments/m05_queue.py --seed 42`` (or ``make lab-m5-queue``).

Alert pool: the default lab simulator (seed 42) scored by a logistic regression fitted on its
time-ordered training split; the top ``alert_share`` of the remaining (validation + test) events
by probability are the alerts. Each simulation seed draws a non-homogeneous Poisson arrival
stream (hourly rates follow the simulator's hour-of-day profile), samples alerts from the pool
and draws exponential review times; every policy then runs on those identical arrivals.
If the validity check (amendment A1 of the pre-registration) fails, policy results are withheld.
"""

from __future__ import annotations

import copy
import json
import time
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import yaml

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from contracts.results import build_envelope, write_results
from fraudlab.queue.des import IN_TIME, mmc_check, simulate
from fraudlab.queue.policies import POLICIES, priority_keys

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "queue.yaml"
PREREG = "docs/preregistration/m5-queue.md"
PAIRS = (("expected_loss", "fifo"), ("probability", "fifo"), ("expected_loss", "probability"))

LIMITATIONS = [
    "Review time is exponential and analysts are identical; real analysts vary and cases have "
    "different handling times.",
    "Alerts do not interact; amounts and probabilities come from simulated data (the lab "
    "simulator scored by a logistic regression).",
    "Utilisation is defined on the mean arrival rate; with the hour-of-day profile, peak hours "
    "run above the mean.",
    "Alerts are resampled with replacement from a fixed pool of scored simulator events.",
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


def derived_seed(seed: int, purpose: int) -> int:
    return int(np.random.SeedSequence([seed, purpose]).generate_state(1)[0])


# ----------------------------------------------------------------------------------- the alerts
def alert_pool(cfg: dict[str, Any], seed: int) -> dict[str, np.ndarray]:
    import warnings

    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    from fraudlab.eval.leaderboard import simulator_dataset, time_split

    warnings.filterwarnings("ignore", category=FutureWarning)
    ds = simulator_dataset({**cfg["simulator"], "min_events": 0}, seed=seed)
    tr, va, te = time_split(ds.time, (0.6, 0.2, 0.2))
    model = Pipeline([("scale", StandardScaler()), ("lr", LogisticRegression(max_iter=1000))])
    model.fit(ds.X[tr], ds.y[tr])
    rest = np.r_[va, te]
    p = model.predict_proba(ds.X[rest])[:, 1]
    k = max(1, round(cfg["alert_share"] * len(rest)))
    top = np.argsort(-p, kind="mergesort")[:k]
    hours = ((ds.time % 86400.0) // 3600.0).astype(int)
    profile = np.bincount(hours, minlength=24).astype(float)
    return {
        "p": p[top],
        "amount": ds.amount[rest][top],
        "is_fraud": ds.y[rest][top].astype(bool),
        "hour_profile": profile / profile.sum(),
    }


def arrivals(
    pool: dict[str, np.ndarray],
    rate_per_hour: float,
    days: int,
    mu: float,
    rng: np.random.Generator,
) -> dict[str, np.ndarray]:
    """Piecewise-constant Poisson arrivals by hour; alerts resampled from the pool."""
    hours = np.arange(days * 24)
    lam = rate_per_hour * 24.0 * pool["hour_profile"][hours % 24]
    counts = rng.poisson(lam)
    t = np.repeat(hours.astype(float), counts) + rng.random(int(counts.sum()))
    t.sort()
    idx = rng.integers(0, len(pool["p"]), len(t))
    return {
        "arrival": t,
        "service": rng.exponential(1.0 / mu, len(t)),
        "p": pool["p"][idx],
        "amount": pool["amount"][idx],
        "is_fraud": pool["is_fraud"][idx],
    }


def _run_policy(a: dict[str, np.ndarray], policy: str, c: int, cfg: dict[str, Any]) -> dict:
    deadline = a["arrival"] + float(cfg["deadline_hours"])
    keys = priority_keys(policy, a["arrival"], a["p"], a["amount"])
    res = simulate(a["arrival"], a["service"], deadline, keys, c, t_end=cfg["days"] * 24.0)
    caught = (res.status == IN_TIME) & a["is_fraud"]
    started = ~np.isnan(res.start)
    ttr = (res.done - a["arrival"])[started]
    return {
        "caught_usd": float(a["amount"][caught].sum()),
        "caught_frauds": int(caught.sum()),
        "expired": int(np.sum(res.status == 2)),
        "late": int(np.sum(res.status == 1)),
        "backlog_end": int(np.sum(res.status == 3)),
        "reviewed": int(started.sum()),
        "p50_hours": float(np.percentile(ttr, 50)) if len(ttr) else 0.0,
        "p95_hours": float(np.percentile(ttr, 95)) if len(ttr) else 0.0,
    }


def run_seed(task: tuple[int, int, dict[str, Any], dict[str, np.ndarray]]) -> dict[str, Any]:
    master, sim_seed, cfg, pool = task
    c, mu = int(cfg["analysts"]), float(cfg["mu"])
    out: dict[str, Any] = {"seed": sim_seed, "utilisation": {}, "staffing": {}}
    for k, rho in enumerate(cfg["utilisation"]):
        a = arrivals(
            pool, rho * c * mu, int(cfg["days"]), mu, np.random.default_rng([master, sim_seed, k])
        )
        row = {pol: _run_policy(a, pol, c, cfg) for pol in POLICIES}
        row["_arrived"] = {
            "alerts": len(a["arrival"]),
            "fraud_usd": float(a["amount"][a["is_fraud"]].sum()),
        }
        out["utilisation"][str(rho)] = row
    st = cfg["staffing"]
    a = arrivals(
        pool,
        st["utilisation_at_10"] * 10 * mu,
        int(cfg["days"]),
        mu,
        np.random.default_rng([master, sim_seed, 999]),
    )
    for n in st["analysts"]:
        out["staffing"][str(n)] = {
            pol: _run_policy(a, pol, int(n), cfg)["caught_usd"] for pol in POLICIES
        }
    return out


# ---------------------------------------------------------------------------------- aggregation
def _ci(samples: np.ndarray, alpha: float) -> tuple[float, float]:
    lo, hi = np.percentile(samples, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(lo), float(hi)


def _gain(a: np.ndarray, b: np.ndarray, idx: np.ndarray, alpha: float) -> dict[str, float]:
    point = a.mean() / b.mean() - 1 if b.mean() > 0 else 0.0
    boot = a[idx].mean(axis=1) / np.maximum(b[idx].mean(axis=1), 1e-12) - 1
    lo, hi = _ci(boot, alpha)
    return {"value": float(point), "ci_low": lo, "ci_high": hi}


def amended_validity(v: dict[str, Any]) -> dict[str, Any]:
    """Criterion 1 as amended (A1 in docs/preregistration/m5-queue.md).

    Per setting, ``runs`` independent M/M/c runs (random order) on the fixed validity seeds; the
    setting passes when the mean signed relative error of the simulated mean wait against Erlang C
    is within +/- ``tolerance``. Every run's signed error, the mean and its standard error are kept.
    """
    seeds = [int(s) for s in v["seeds"]]
    if len(seeds) != int(v["runs"]):
        raise ValueError(f"validity: {len(seeds)} seeds for {v['runs']} runs (amendment A1)")
    settings = []
    for rho in v["rho"]:
        errs = []
        for s in seeds:
            r = mmc_check(rho, v["mu"], v["c"], v["n_arrivals"], v["warmup"], s)
            errs.append(
                (r["simulated_wait_hours"] - r["erlang_c_wait_hours"]) / r["erlang_c_wait_hours"]
            )
        e = np.array(errs)
        mean = float(e.mean())
        se = float(e.std(ddof=1) / np.sqrt(len(e))) if len(e) > 1 else float("nan")
        settings.append(
            {
                "rho": rho,
                "c": v["c"],
                "mu": v["mu"],
                "n_arrivals": v["n_arrivals"],
                "warmup": v["warmup"],
                "seeds": seeds,
                "signed_rel_errors": [float(x) for x in e],
                "mean_signed_rel_error": mean,
                "standard_error": se,
                "pass": bool(abs(mean) <= v["tolerance"]),
            }
        )
    return {
        "amendment": v["amendment"],
        "rule": f"mean signed relative error over {len(seeds)} runs within "
        f"+/-{v['tolerance']:g} of Erlang C, every setting",
        "settings": settings,
        "all_pass": all(r["pass"] for r in settings),
    }


def registered_check(cfg: dict[str, Any], seed: int) -> dict[str, Any]:
    """The check as first registered (one run per setting), kept for the record; not a criterion."""
    v, reg = cfg["validity"], cfg["registered_check"]
    rows = [
        mmc_check(
            rho, v["mu"], v["c"], reg["n_arrivals"], v["warmup"], derived_seed(seed, 3000 + i)
        )
        for i, rho in enumerate(v["rho"])
    ]
    for r in rows:
        r["pass"] = bool(r["rel_error"] <= reg["tolerance"])
    return {
        "status": f"superseded by amendment {v['amendment']}; reported for the record, "
        "not a criterion",
        "checks": rows,
        "all_pass": all(r["pass"] for r in rows),
    }


def _validity(cfg: dict[str, Any], seed: int) -> dict[str, Any]:
    out = amended_validity(cfg["validity"])
    out["registered_check_superseded"] = registered_check(cfg, seed)
    return out


def run_queue(
    cfg: dict[str, Any],
    seed: int = 42,
    out_json: str | Path | None = None,
    out_figure: str | Path | None = None,
    log: Any = None,
) -> dict[str, Any]:
    t0 = time.time()
    say = log or (lambda *_: None)
    validity = _validity(cfg, seed)
    say(f"validity: all pass = {validity['all_pass']}")
    pool = alert_pool(cfg, seed)
    tasks = [
        (seed, int(cfg["seeds"]["first"]) + i, cfg, pool) for i in range(int(cfg["seeds"]["count"]))
    ]
    workers = int(cfg.get("workers", 1))
    if workers <= 1:
        reps = [run_seed(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as ex:
            reps = list(ex.map(run_seed, tasks, chunksize=1))
    say(f"m5-queue: {len(reps)} seeds done")

    alpha = float(cfg["bootstrap"]["alpha"])
    rng = np.random.default_rng(derived_seed(seed, 5000))
    n = len(reps)
    idx = rng.integers(0, n, size=(int(cfg["bootstrap"]["n_resamples"]), n))
    table: dict[str, Any] = {}
    for rho in map(str, cfg["utilisation"]):
        pols = {}
        caught = {}
        for pol in POLICIES:
            vals = {
                k: np.array([r["utilisation"][rho][pol][k] for r in reps], float)
                for k in reps[0]["utilisation"][rho][pol]
            }
            caught[pol] = vals["caught_usd"]
            lo, hi = _ci(vals["caught_usd"][idx].mean(axis=1), alpha)
            pols[pol] = {k: float(v.mean()) for k, v in vals.items()}
            pols[pol]["caught_usd_ci"] = [lo, hi]
        arrived = {
            k: float(np.mean([r["utilisation"][rho]["_arrived"][k] for r in reps]))
            for k in ("alerts", "fraud_usd")
        }
        table[rho] = {
            "policies": pols,
            "arrived": arrived,
            "gains": {f"{a}_vs_{b}": _gain(caught[a], caught[b], idx, alpha) for a, b in PAIRS},
        }

    curve = []
    for nn in map(str, cfg["staffing"]["analysts"]):
        curve.append(
            {
                "analysts": int(nn),
                **{pol: float(np.mean([r["staffing"][nn][pol] for r in reps])) for pol in POLICIES},
            }
        )
    smallest = {}
    for pol in POLICIES:
        best = max(row[pol] for row in curve)
        smallest[pol] = next(row["analysts"] for row in curve if row[pol] >= 0.95 * best)
    staffing = {
        "curve": curve,
        "smallest_n_95pct": smallest,
        "arrival_rate_per_hour": cfg["staffing"]["utilisation_at_10"] * 10 * cfg["mu"],
    }

    th = cfg["thresholds"]
    over = {rho: table[rho]["gains"]["expected_loss_vs_fifo"] for rho in table if float(rho) >= 1.0}
    ample = {
        rho: max(abs(g["value"]) for g in table[rho]["gains"].values())
        for rho in table
        if float(rho) <= 0.7
    }
    criteria = {
        "validity": {
            "amendment": validity["amendment"],
            "all_pass": validity["all_pass"],
            "mean_signed_rel_errors": [r["mean_signed_rel_error"] for r in validity["settings"]],
        },
        "overload_gain": {
            "by_utilisation": over,
            "pass": bool(over)
            and all(
                g["value"] >= th["overload_min_gain"] and g["ci_low"] > 0 for g in over.values()
            ),
        },
        "ample_capacity_equal": {
            "max_abs_diff_by_utilisation": ample,
            "pass": bool(ample) and all(v < th["ample_max_abs_diff"] for v in ample.values()),
        },
        "deadline_property_test": "tests/fraudlab/m5_queue/test_des.py::test_deadline_accounting_property",
    }
    withheld = not validity["all_pass"]
    if withheld:
        note = "withheld: the validity check (amendment A1) failed (see validity); not reported"
        criteria["overload_gain"] = {"status": note}
        criteria["ample_capacity_equal"] = {"status": note}
    metrics: dict[str, dict[str, Any]] = {
        "validity": {"value": validity},
        "pool": {
            "value": {
                "alerts": len(pool["p"]),
                "fraud_share": float(pool["is_fraud"].mean()),
                "mean_amount": float(pool["amount"].mean()),
            }
        },
        "seeds": {"value": [reps[0]["seed"], reps[-1]["seed"]], "n": n},
        "policy_results_withheld": {"value": withheld},
        "preregistered_criteria": {"value": criteria},
    }
    if not withheld:
        metrics["utilisation"] = {"value": table}
        metrics["staffing"] = {"value": staffing}
        for rho, row in table.items():
            g = row["gains"]["expected_loss_vs_fifo"]
            metrics[f"gain_expected_loss_vs_fifo_rho_{rho}"] = {
                **g,
                "n": n,
                "unit": "relative $ caught",
            }
    else:
        metrics["utilisation"] = {"value": {"status": "withheld"}}
        metrics["staffing"] = {"value": {"status": "withheld"}}
        metrics["unreported_results_for_review"] = {
            "value": {"utilisation": table, "staffing": staffing}
        }

    artifacts = None
    if out_figure is not None and not withheld:
        f = Path(out_figure)
        artifacts = [str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f)]
    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        config={k: v for k, v in cfg.items() if k != "workers"},
        data_paths=[],
        metrics=json.loads(json.dumps(metrics)),
        preregistration=PREREG,
        limitations=LIMITATIONS,
        runtime_seconds=time.time() - t0,
        data_kind="simulated",
        artifacts=artifacts,
    )
    if out_json is not None:
        write_results(out_json, env)
        if artifacts:
            plot_queue(out_json, out_figure)
    return env


def plot_queue(results_json: str | Path, out_path: str | Path) -> dict[str, Any]:
    """$ caught by utilisation and the staffing curve, from the results file only."""
    env = json.loads(Path(results_json).read_text())
    table = env["metrics"]["utilisation"]["value"]
    staffing = env["metrics"]["staffing"]["value"]
    if "status" in table:
        raise ValueError(f"{results_json}: policy results are withheld")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4), dpi=110)
    rhos = sorted(table, key=float)
    plotted: dict[str, Any] = {}
    for pol in POLICIES:
        ys = [table[r]["policies"][pol]["caught_usd"] for r in rhos]
        lo = [ys[i] - table[r]["policies"][pol]["caught_usd_ci"][0] for i, r in enumerate(rhos)]
        hi = [table[r]["policies"][pol]["caught_usd_ci"][1] - ys[i] for i, r in enumerate(rhos)]
        a1.errorbar([float(r) for r in rhos], ys, yerr=[lo, hi], marker="o", capsize=3, label=pol)
        xs = [row["analysts"] for row in staffing["curve"]]
        a2.plot(xs, [row[pol] for row in staffing["curve"]], marker="o", label=pol)
        plotted[pol] = ys
    a1.set_xlabel("mean utilisation")
    a1.set_ylabel("$ caught within 24 h (mean per 30 days)")
    a1.legend()
    a2.set_xlabel("analysts")
    a2.set_ylabel("$ caught within 24 h")
    a2.set_title(f"staffing at {staffing['arrival_rate_per_hour']:.0f} alerts/hour")
    a2.legend()
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return plotted
