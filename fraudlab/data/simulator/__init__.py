"""M2 card transaction simulator: seeded entities, benign behaviour and four attack scenarios,
emitted as contract ``payment_attempt`` events (``source=card``) with ``ground_truth``.

    from fraudlab.data.simulator import load_config, simulate
    sim = simulate(load_config(), seed=42)
    sim.events      # list of payment_attempt dicts, time-ordered
    sim.frame()     # flat DataFrame (+ customer peak hour)

CLI: ``python -m fraudlab.data.simulator --seed 42`` (``make lab-simulate``).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from contracts import SCHEMA_VERSION
from contracts.canonical import canonical_json, sha256_hex
from fraudlab.data.simulator.attacks import GENERATORS, SCENARIOS, expected_scenario_events
from fraudlab.data.simulator.behavior import benign_events
from fraudlab.data.simulator.entities import Entities, build_entities

__all__ = [
    "SCENARIOS",
    "Simulation",
    "events_hash",
    "expected_scenario_events",
    "load_config",
    "simulate",
    "to_frame",
]

ROOT = Path(__file__).resolve().parents[3]
CONFIG_PATH = ROOT / "configs" / "lab" / "simulator.yaml"
# Fixed order of independent random streams: adding or resizing one never moves another.
STREAMS = ("entities", "collusion_merchants", "benign", *SCENARIOS)


def _merge_strict(base: dict[str, Any], extra: dict[str, Any], path: str = "") -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if k not in out:
            raise KeyError(f"unknown simulator config key {path}{k!r}")
        if isinstance(v, dict) and isinstance(out[k], dict):
            out[k] = _merge_strict(out[k], v, f"{path}{k}.")
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(
    path: str | Path | None = None, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    cfg = yaml.safe_load(Path(path or CONFIG_PATH).read_text())
    cfg = _merge_strict(cfg, overrides or {})
    if int(cfg["days"]) < 1:
        raise ValueError("days must be >= 1")
    if int(cfg["entities"]["n_customers"]) < 1 or int(cfg["entities"]["n_merchants"]) < 1:
        raise ValueError("need at least one customer and one merchant")
    return cfg


@dataclass
class Simulation:
    events: list[dict[str, Any]]
    entities: Entities
    config: dict[str, Any]
    seed: int

    def frame(self) -> pd.DataFrame:
        df = to_frame(self.events)
        peak = df["customer_id"].map(self.entities.customers["peak_hour"])
        hour = ((df["event_ts"] - self.config["start_ts"]) % 86400) / 3600
        df["hour_offset_from_peak"] = ((hour - peak + 12) % 24) - 12
        return df


def simulate(cfg: dict[str, Any], seed: int = 42) -> Simulation:
    if seed < 0:
        raise ValueError("seed must be >= 0")
    rngs = dict(
        zip(
            STREAMS,
            (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(len(STREAMS))),
            strict=True,
        )
    )
    ent = build_entities(cfg, rngs["entities"], rngs["collusion_merchants"])
    raw = benign_events(cfg, ent, rngs["benign"])
    for name in SCENARIOS:
        raw.extend(GENERATORS[name](cfg, ent, rngs[name]))
    raw.sort(key=lambda e: e["event_ts"])  # stable: ties keep stream order
    events = []
    for i, e in enumerate(raw):
        events.append(
            {
                "schema_version": SCHEMA_VERSION,
                "event_type": "payment_attempt",
                "event_id": f"evt-{seed}-{i:08d}",
                "source": "card",
                "currency": cfg["currency"],
                **e,
            }
        )
    return Simulation(events, ent, cfg, seed)


def to_frame(events: list[dict[str, Any]]) -> pd.DataFrame:
    """Flatten events: geo and ground_truth become columns."""
    rows = []
    for e in events:
        g, gt = e["geo"], e.get("ground_truth", {})
        row = {k: v for k, v in e.items() if k not in ("geo", "ground_truth")}
        row.update(
            country=g["country"],
            region=g.get("region"),
            lat=g.get("lat"),
            lon=g.get("lon"),
            is_fraud=bool(gt.get("is_fraud", False)),
            scenario=gt.get("scenario", "unknown"),
        )
        rows.append(row)
    return pd.DataFrame(rows)


def events_hash(events: list[dict[str, Any]]) -> str:
    return sha256_hex(canonical_json(events))
