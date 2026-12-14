"""Simulator producer: publishes payment_attempt events keyed by card id, with injected faults.

Faults, so the pipeline has real problems to solve: ~0.5% duplicates (byte-identical re-sends a
little later), ~2% late events (arriving up to ~6 h out of event-time order, within the allowed
lateness) and ~0.1% malformed records (truncated JSON or contract violations) next to real events.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import numpy as np

from fraudlab.features.definitions import ALLOWED_LATENESS_SECONDS
from fraudlab.features.replay import arrival_order
from streaming.schemas import message_key, serialize

Message = tuple[bytes | None, bytes, str]  # key, value, kind (event | duplicate | malformed)


@dataclass(frozen=True)
class FaultConfig:
    duplicate_rate: float = 0.005
    late_rate: float = 0.02
    malformed_rate: float = 0.001
    max_late_seconds: float = 0.95 * ALLOWED_LATENESS_SECONDS
    max_duplicate_gap: int = 50


@dataclass(frozen=True)
class ProduceReport:
    events: int
    messages: int
    duplicates: int
    malformed: int
    out_of_order: int
    max_lateness_seconds: float


def _malformed(event: dict[str, Any], kind: int) -> bytes:
    if kind == 0:
        raw = serialize(event)
        return raw[: len(raw) // 2]  # truncated JSON
    bad = dict(event)
    if kind == 1:
        bad.pop("amount_cents")
    else:
        bad["amount_cents"] = "12.50 USD"
    return json.dumps(bad, sort_keys=True).encode()


def plan_messages(
    events: list[dict[str, Any]], seed: int = 42, faults: FaultConfig | None = None
) -> tuple[list[Message], ProduceReport]:
    f = faults or FaultConfig()
    ordered = arrival_order(
        events,
        seed=seed,
        late_fraction=f.late_rate,
        too_late_fraction=0.0,
        max_late_seconds=f.max_late_seconds,
    )
    rng = np.random.default_rng(np.random.SeedSequence([seed, 7]))
    n = len(ordered)
    dup = rng.random(n) < f.duplicate_rate
    gap = rng.integers(1, f.max_duplicate_gap + 1, n)
    mal = rng.random(n) < f.malformed_rate
    mal_kind = rng.integers(0, 3, n)

    scheduled: dict[int, list[Message]] = {}
    msgs: list[Message] = []
    watermark, out_of_order, max_late = float("-inf"), 0, 0.0
    for i, e in enumerate(ordered):
        key, value = message_key(e), serialize(e)
        ts = float(e["event_ts"])
        if ts < watermark:
            out_of_order += 1
            max_late = max(max_late, watermark - ts)
        watermark = max(watermark, ts)
        msgs.append((key, value, "event"))
        if mal[i]:
            msgs.append((key, _malformed(e, int(mal_kind[i])), "malformed"))
        if dup[i]:
            scheduled.setdefault(i + int(gap[i]), []).append((key, value, "duplicate"))
        msgs.extend(scheduled.pop(i, []))
    for i in sorted(scheduled):
        msgs.extend(scheduled[i])
    report = ProduceReport(
        events=n,
        messages=len(msgs),
        duplicates=int(dup.sum()),
        malformed=int(mal.sum()),
        out_of_order=out_of_order,
        max_lateness_seconds=max_late,
    )
    return msgs, report


def publish(
    producer: Any,
    topic: str,
    events: list[dict[str, Any]],
    seed: int = 42,
    faults: FaultConfig | None = None,
) -> ProduceReport:
    msgs, report = plan_messages(events, seed, faults)
    for key, value, _ in msgs:
        producer.send(topic, key, value)
    producer.flush()
    return report
