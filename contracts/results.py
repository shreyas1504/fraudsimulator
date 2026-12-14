"""Results-JSON envelope: provenance (git SHA, config hash, data hash, seed) on every number."""

from __future__ import annotations

import json
import platform
import re
import subprocess
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from . import SCHEMA_VERSION
from .canonical import canonical_json, sha256_hex
from .validate import validate

VOLATILE_PROVENANCE = ("runtime_seconds", "python", "git_sha", "git_dirty")
# A metric may carry `"volatile": true` to say its value is a wall-clock measurement. Only metrics whose
# name looks like a timing (latency, *_ms, *_seconds, throughput) are honoured, so the flag cannot be used
# to hide a nondeterministic accuracy number from the determinism check.
TIMING_METRIC = re.compile(r"(latency|_ms$|_seconds$|throughput|per_second)")
VOLATILE_METRIC_FIELDS = ("value", "ci_low", "ci_high")


def _git(*args: str, cwd: Path | None = None) -> str:
    try:
        out = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
        ).stdout
        return out.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def git_sha(cwd: Path | None = None) -> str:
    return _git("rev-parse", "HEAD", cwd=cwd) or "0000000-nogit"


def git_dirty(cwd: Path | None = None) -> bool:
    return bool(_git("status", "--porcelain", "--untracked-files=no", cwd=cwd))


def config_hash(config: Any) -> str:
    return sha256_hex(canonical_json(config))


def data_hash(paths: Iterable[str | Path]) -> str:
    """Hash of the content of every input file (sorted by name); sha256('') if there are none."""
    h = []
    for p in sorted(Path(x) for x in paths):
        h.append(f"{p.name}:{sha256_hex(p.read_bytes())}")
    return sha256_hex("\n".join(h).encode())


def build_envelope(
    *,
    task: str,
    experiment: str,
    seed: int,
    config: Any,
    data_paths: Iterable[str | Path],
    metrics: dict[str, dict[str, Any]],
    preregistration: str | None,
    limitations: list[str],
    runtime_seconds: float,
    data_kind: str = "simulated",
    artifacts: list[str] | None = None,
) -> dict[str, Any]:
    env: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "task": task,
        "experiment": experiment,
        "created_at": time.time(),
        "preregistration": preregistration,
        "provenance": {
            "git_sha": git_sha(),
            "git_dirty": git_dirty(),
            "config_hash": config_hash(config),
            "data_hash": data_hash(data_paths),
            "seed": seed,
            "runtime_seconds": runtime_seconds,
            "python": platform.python_version(),
        },
        "metrics": metrics,
        "data_kind": data_kind,
        "limitations": limitations,
    }
    if artifacts:
        env["artifacts"] = artifacts
    return env


def validate_envelope(env: dict[str, Any]) -> None:
    validate(env, "results_envelope")


def write_results(path: str | Path, env: dict[str, Any]) -> None:
    validate_envelope(env)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(env, indent=2, sort_keys=True) + "\n")


def results_hash(env: dict[str, Any]) -> str:
    """Determinism hash: everything except wall-clock and environment fields.
    Two runs with the same seed, config and data must give the same hash."""
    stable = json.loads(json.dumps(env))
    stable.pop("created_at", None)
    for key in VOLATILE_PROVENANCE:
        stable.get("provenance", {}).pop(key, None)
    for name, metric in stable.get("metrics", {}).items():
        if (
            isinstance(metric, dict)
            and metric.get("volatile") is True
            and TIMING_METRIC.search(name)
        ):
            for field in VOLATILE_METRIC_FIELDS:
                metric.pop(
                    field, None
                )  # the key and the flag stay in the hash; the measured value does not
    return sha256_hex(canonical_json(stable))
