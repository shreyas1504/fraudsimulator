"""Load and format results JSON. The only source of numbers for the app."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from contracts.results import validate_envelope

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {"gates"}


def results_dir() -> Path:
    """results/ in the repository, or AGENTGUARD_RESULTS_DIR (used by tests and deployments)."""
    override = os.environ.get("AGENTGUARD_RESULTS_DIR")
    return Path(override) if override else ROOT / "results"


@dataclass
class Loaded:
    path: Path
    envelope: dict[str, Any]


@dataclass
class LoadedResults:
    ok: list[Loaded] = field(default_factory=list)
    problems: list[tuple[Path, str]] = field(default_factory=list)


def load_results(directory: Path | None = None) -> LoadedResults:
    base = directory or results_dir()
    out = LoadedResults()
    if not base.exists():
        return out
    for path in sorted(base.rglob("*.json")):
        rel = path.relative_to(base)
        if rel.parts[0] in SKIP_DIRS:
            continue
        try:
            env = json.loads(path.read_text())
            validate_envelope(env)
        except Exception as exc:  # report, never crash the page
            out.problems.append((path, f"{type(exc).__name__}: {str(exc).splitlines()[0]}"))
            continue
        out.ok.append(Loaded(path, env))
    return out


def _num(x: Any) -> str:
    if isinstance(x, bool) or x is None:
        return str(x)
    if isinstance(x, int):
        return f"{x:,}"
    if isinstance(x, float):
        return f"{x:.4f}"
    return str(x)


def format_metric(metric: dict[str, Any]) -> str:
    """Value with its confidence interval when the file has one."""
    value = metric.get("value")
    if value is None:
        return "n/a"
    text = _num(value) if not isinstance(value, (list, dict)) else str(value)
    if "ci_low" in metric and "ci_high" in metric:
        text += f" [{_num(metric['ci_low'])}, {_num(metric['ci_high'])}]"
    return text
