"""Lab pages: pick a results envelope and turn its metrics into tables. No Streamlit here.

Every number comes from a results file under ``results/lab``. Tables are built from metric names
(``<dataset>_<model>_pr_auc``, ``gain_expected_loss_vs_fifo_rho_<u>``), so a rerun with more
models, datasets or utilisation levels shows up without a code change.
"""

from __future__ import annotations

import itertools
import re
from pathlib import Path
from typing import Any

import numpy as np

from contracts.policy import CostConfig

from .results import Loaded, LoadedResults, format_metric, results_dir

MISSING = "No results for this page yet. Run `make reproduce` (or the experiment named above) to generate them."
LEADERBOARD_COLUMNS = ("pr_auc", "recall_at_1pct_fpr", "cost_per_10k")
POLICIES = ("approve_all", "best_single_threshold", "two_way_expected_cost", "three_way")
GAIN_PREFIX = "gain_expected_loss_vs_fifo_rho_"


def by_experiment(loaded: LoadedResults, experiment: str) -> list[Loaded]:
    return [item for item in loaded.ok if item.envelope["experiment"].startswith(experiment)]


def label(item: Loaded) -> str:
    env = item.envelope
    return f"{item.path.name} ({env['data_kind']})"


def provenance(env: dict[str, Any]) -> str:
    prov = env["provenance"]
    text = (
        f"{env['task']} / {env['experiment']} | data_kind {env['data_kind']} | seed {prov['seed']} | "
        f"git {prov['git_sha']:.7} | config {prov['config_hash']:.8}"
    )
    if env.get("preregistration"):
        text += f" | pre-registration {env['preregistration']}"
    return text


def metric_rows(env: dict[str, Any], names: list[str] | tuple[str, ...]) -> list[dict[str, str]]:
    metrics = env["metrics"]
    return [
        {
            "metric": name,
            "value": format_metric(metrics[name]),
            "unit": metrics[name].get("unit", ""),
            "n": "" if metrics[name].get("n") is None else f"{metrics[name]['n']:,}",
        }
        for name in names
        if name in metrics
    ]


def _passes(node: Any) -> list[bool]:
    if isinstance(node, bool):
        return [node]
    if isinstance(node, dict):
        if isinstance(node.get("pass"), bool):
            return [node["pass"]]
        return [b for v in node.values() for b in _passes(v)]
    return []


def criteria_summary(env: dict[str, Any]) -> tuple[int, int] | None:
    """(criteria passed, criteria checked) from the ``preregistered_criteria`` metric."""
    crit = env["metrics"].get("preregistered_criteria")
    if crit is None:
        return None
    flags = _passes(crit["value"])
    return sum(flags), len(flags)


def overview_rows(loaded: LoadedResults) -> list[dict[str, str]]:
    rows = []
    for item in loaded.ok:
        if item.path.parent.name != "lab":
            continue
        env = item.envelope
        crit = criteria_summary(env)
        rows.append(
            {
                "file": item.path.name,
                "task": env["task"],
                "experiment": env["experiment"],
                "data_kind": env["data_kind"],
                "pre-registered criteria passed": "" if crit is None else f"{crit[0]} of {crit[1]}",
                "seed": str(env["provenance"]["seed"]),
                "git": f"{env['provenance']['git_sha']:.7}",
            }
        )
    return rows


def datasets(env: dict[str, Any], suffix: str, exclude: tuple[str, ...] = ()) -> list[str]:
    """Dataset prefixes of metrics named ``<dataset>_<something><suffix>``."""
    found = set()
    for name in env["metrics"]:
        if name.endswith(suffix) and not any(x in name for x in exclude):
            found.add(name.split("_", 1)[0])
    return sorted(found)


def leaderboard_rows(env: dict[str, Any], dataset: str) -> list[dict[str, Any]]:
    metrics = env["metrics"]
    pattern = re.compile(rf"^{re.escape(dataset)}_(.+)_pr_auc$")
    models = [
        m.group(1) for name in metrics if (m := pattern.match(name)) and m.group(1) != "prior_floor"
    ]
    models.sort(key=lambda model: -metrics[f"{dataset}_{model}_pr_auc"]["value"])
    rows = []
    for model in models:
        row: dict[str, Any] = {"model": model}
        for key in LEADERBOARD_COLUMNS:
            metric = metrics.get(f"{dataset}_{model}_{key}")
            row[key] = "n/a" if metric is None else format_metric(metric)
        rows.append(row)
    return rows


def decision_rows(env: dict[str, Any], dataset: str) -> list[dict[str, str]]:
    metrics = env["metrics"]
    rows = []
    for policy in POLICIES:
        name = f"{dataset}_{policy}_cost_per_10k"
        if policy == "two_way_expected_cost":
            name = f"{dataset}_two_way_expected_cost_cost_per_10k"
        if name in metrics:
            rows.append({"policy": policy, "cost_per_10k": format_metric(metrics[name])})
    return rows


def action_thresholds(cost: CostConfig, amount: float) -> dict[str, float]:
    """Smallest fraud probability at which step-up (or anything stricter) and decline become the
    cheapest action for a payment of ``amount``. Each action's expected cost is linear in the
    probability, so the cheapest action only changes where two lines cross; each interval between
    crossings is decided by the M4 ``cheapest`` itself."""
    from fraudlab.decision.costs import cheapest, expected_costs

    a = np.array([amount], float)
    at0, at1 = expected_costs(np.array([0]), a, cost), expected_costs(np.array([1]), a, cost)
    lines = [(float(at0[k][0]), float(at1[k][0] - at0[k][0])) for k in at0]
    points = {0, 1}
    for i, (ai, bi) in enumerate(lines):
        for aj, bj in lines[i + 1 :]:
            if bi != bj and 0 < (cross := (aj - ai) / (bi - bj)) < 1:
                points.add(cross)
    edges = sorted(points)
    out = {"step_up": 1, "decline": 1}
    for lo, hi in itertools.pairwise(edges):
        code = int(cheapest(np.array([(lo + hi) / 2]), a, cost)[0])
        if code >= 1:
            out["step_up"] = min(out["step_up"], lo)
        if code == 2:
            out["decline"] = min(out["decline"], lo)
    return {k: float(v) for k, v in out.items()}


def queue_rows(env: dict[str, Any]) -> list[dict[str, Any]]:
    metrics = env["metrics"]
    rows = [
        {
            "utilisation": float(name[len(GAIN_PREFIX) :]),
            "gain_vs_fifo": format_metric(m),
            "unit": m.get("unit", ""),
            "runs": m.get("n", ""),
        }
        for name, m in metrics.items()
        if name.startswith(GAIN_PREFIX)
    ]
    return sorted(rows, key=lambda r: r["utilisation"])


def staffing_rows(env: dict[str, Any]) -> list[dict[str, Any]]:
    staffing = env["metrics"].get("staffing", {}).get("value") or {}
    return list(staffing.get("curve", []))


def figure_path(env: dict[str, Any]) -> Path | None:
    """The envelope's first figure, resolved under the results folder the app reads."""
    for artifact in env.get("artifacts") or []:
        rel = Path(artifact)
        if rel.parts and rel.parts[0] == "results":
            rel = Path(*rel.parts[1:])
        path = results_dir() / rel
        if path.suffix == ".png" and path.exists():
            return path
    return None
