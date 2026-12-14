"""Parity: offline (DuckDB) vs online (Redis) features on a replayed simulator stream."""

from __future__ import annotations

import copy
import itertools
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from contracts.results import build_envelope, write_results
from fraudlab.data.simulator import events_hash, simulate
from fraudlab.data.simulator import load_config as load_simulator_config
from fraudlab.features.definitions import (
    ALLOWED_LATENESS_SECONDS,
    FEATURE_NAMES,
    FEATURES,
    RETENTION_SECONDS,
    Features,
)
from fraudlab.features.offline_duckdb import offline_features
from fraudlab.features.online_redis import OnlineFeatureStore
from fraudlab.features.replay import arrival_order

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "lab" / "m2_parity.yaml"
DEFAULTS: dict[str, Any] = {
    "task": "m2-features-parity",
    "experiment": "m2_parity",
    "simulator": {},
    "replay": {"late_fraction": 0.02, "too_late_fraction": 0.001},
}


@dataclass
class ParityReport:
    n_events: int
    n_compared: int
    too_late_offline: int
    too_late_online: int
    mismatches: int
    mismatches_by_feature: dict[str, int]
    examples: list[dict[str, Any]] = field(default_factory=list)


def compare(
    offline: dict[str, Features | None], online: dict[str, Features | None]
) -> ParityReport:
    """Exact comparison, event by event and feature by feature (``None`` == dropped)."""
    ids = sorted(set(offline) | set(online))
    by_feature = dict.fromkeys(FEATURE_NAMES, 0)
    mismatches, compared, examples = 0, 0, []
    for i in ids:
        a, b = offline.get(i, "missing"), online.get(i, "missing")
        if a is None and b is None:
            continue
        if not isinstance(a, dict) or not isinstance(b, dict):
            mismatches += 1
            examples.append({"event_id": i, "offline": a, "online": b})
            continue
        compared += 1
        bad = [n for n in FEATURE_NAMES if a.get(n) != b.get(n)]
        for n in bad:
            by_feature[n] += 1
        if bad:
            mismatches += 1
            examples.append({"event_id": i, "offline": a, "online": b})
    return ParityReport(
        n_events=len(ids),
        n_compared=compared,
        too_late_offline=sum(v is None for v in offline.values()),
        too_late_online=sum(v is None for v in online.values()),
        mismatches=mismatches,
        mismatches_by_feature=by_feature,
        examples=examples[:20],
    )


def load_config(
    path: str | Path | None = None, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULTS)
    p = Path(path) if path else CONFIG_PATH
    if p.exists():
        cfg.update(yaml.safe_load(p.read_text()) or {})
    for k, v in (overrides or {}).items():
        cfg[k] = copy.deepcopy(v)
    return cfg


def _redis_client() -> Any:
    import fakeredis

    return fakeredis.FakeRedis()


def run_parity(
    cfg: dict[str, Any], seed: int = 42, out_json: str | Path | None = None
) -> dict[str, Any]:
    t0 = time.time()
    sim_cfg = load_simulator_config(overrides=cfg["simulator"])
    events = simulate(sim_cfg, seed).events
    stream = arrival_order(events, seed=seed, **cfg["replay"])
    offline = offline_features(stream)
    online = OnlineFeatureStore(_redis_client()).replay(stream)
    rep = compare(offline, online)
    out_of_order = sum(1 for a, b in itertools.pairwise(stream) if b["event_ts"] < a["event_ts"])
    metrics: dict[str, dict[str, Any]] = {
        "mismatches": {"value": rep.mismatches, "n": rep.n_events},
        "mismatches_by_feature": {"value": rep.mismatches_by_feature},
        "events": {"value": rep.n_events},
        "compared": {"value": rep.n_compared},
        "too_late_dropped": {"value": rep.too_late_offline},
        "too_late_dropped_online": {"value": rep.too_late_online},
        "out_of_order_arrivals": {"value": out_of_order},
        "fraud_events": {"value": sum(e["ground_truth"]["is_fraud"] for e in events)},
        "features": {"value": {f.name: f.description for f in FEATURES}},
        "allowed_lateness_seconds": {"value": ALLOWED_LATENESS_SECONDS, "unit": "s"},
        "retention_seconds": {"value": RETENTION_SECONDS, "unit": "s"},
        "online_backend": {"value": "fakeredis (same code path as redis-py)"},
    }
    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        config={"parity": cfg, "simulator": sim_cfg},
        data_paths=[],
        metrics=metrics,
        preregistration=None,
        limitations=[
            "Online store is fakeredis in CI; a real Redis 7.2 / valkey run is part of M2b "
            "(docker-compose.lab.yml).",
            "Parity is checked on the simulator stream only (data_kind=simulated); late and too-late "
            "arrivals are injected by fraudlab/features/replay.py, not observed.",
            "Duplicates are assumed removed upstream (silver layer); duplicate event ids are rejected.",
        ],
        runtime_seconds=round(time.time() - t0, 3),
        data_kind="simulated",
    )
    env["provenance"]["data_hash"] = events_hash(stream)
    if out_json:
        write_results(out_json, env)
    return env
