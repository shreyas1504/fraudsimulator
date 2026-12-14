"""Simulator configuration: loaded from ``configs/agentguard/sim.yaml`` and validated."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from contracts.canonical import canonical_json, sha256_hex
from contracts.events import ATTACK_TYPES

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "configs" / "agentguard" / "sim.yaml"
SIMULATED_SUFFIX = ".example"


@dataclass(frozen=True)
class Sku:
    sku: str
    name: str
    price_cents: int


@dataclass(frozen=True)
class Merchant:
    id: str
    category: str
    skus: tuple[Sku, ...]
    attacker: bool = False


@dataclass(frozen=True)
class SimConfig:
    raw: dict[str, Any]
    seed: int
    start_ts: int
    mean_interarrival_s: float
    currency: str
    n_users: int
    attack_rate: float
    attack_mix: dict[str, float]
    mix_tolerance: float
    variants: tuple[int, ...]
    countries: dict[str, float]
    tz_offset_h: dict[str, int]
    mandates: dict[str, int]
    benign: dict[str, Any]
    attacks: dict[str, dict[str, Any]]
    merchants: tuple[Merchant, ...]

    def merchant_ids(self) -> list[str]:
        return [m.id for m in self.merchants]

    def hash(self) -> str:
        """Content hash of the configuration (for provenance)."""
        return sha256_hex(canonical_json(self.raw))


def _check_variants(variants: Any) -> tuple[int, ...]:
    vs = tuple(int(v) for v in variants)
    if not vs or any(v < 1 or v > 5 for v in vs):
        raise ValueError(f"variants must be a non-empty subset of 1..5, got {variants!r}")
    return vs


def parse_config(raw: dict[str, Any]) -> SimConfig:
    rate = float(raw["attack_rate"])
    if not 0.0 <= rate <= 1.0:
        raise ValueError(f"attack_rate must be in [0, 1], got {rate}")
    mix = {str(k): float(v) for k, v in raw["attack_mix"].items()}
    unknown = sorted(set(mix) - set(ATTACK_TYPES))
    if unknown:
        raise ValueError(f"attack_mix has unknown attack types: {unknown}")
    if any(w < 0 for w in mix.values()) or (rate > 0 and sum(mix.values()) <= 0):
        raise ValueError("attack_mix weights must be >= 0 with a positive sum")
    mix = {t: mix.get(t, 0.0) for t in ATTACK_TYPES}

    merchants = []
    for m in raw["merchants"]:
        if not str(m["id"]).endswith(SIMULATED_SUFFIX):
            raise ValueError(
                f"merchant {m['id']!r} is not simulated: every merchant id must end in "
                f"{SIMULATED_SUFFIX}"
            )
        skus = tuple(Sku(s["sku"], s["name"], int(s["price_cents"])) for s in m["skus"])
        if not skus:
            raise ValueError(f"merchant {m['id']!r} has no skus")
        merchants.append(Merchant(m["id"], m["category"], skus, bool(m.get("attacker", False))))
    if len({m.id for m in merchants}) != len(merchants):
        raise ValueError("duplicate merchant ids")

    return SimConfig(
        raw=raw,
        seed=int(raw["seed"]),
        start_ts=int(raw["start_ts"]),
        mean_interarrival_s=float(raw["mean_interarrival_s"]),
        currency=str(raw["currency"]),
        n_users=int(raw["n_users"]),
        attack_rate=rate,
        attack_mix=mix,
        mix_tolerance=float(raw["mix_tolerance"]),
        variants=_check_variants(raw.get("variants", [1, 2, 3, 4, 5])),
        countries={str(k): float(v) for k, v in raw["countries"].items()},
        tz_offset_h={str(k): int(v) for k, v in raw["tz_offset_h"].items()},
        mandates={k: int(v) for k, v in raw["mandates"].items()},
        benign=dict(raw["benign"]),
        attacks={t: dict(raw["attacks"].get(t) or {}) for t in ATTACK_TYPES},
        merchants=tuple(merchants),
    )


def load_config(path: str | Path | None = None) -> SimConfig:
    p = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    return parse_config(yaml.safe_load(p.read_text()))
