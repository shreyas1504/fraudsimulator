"""Feature definitions: the single source of truth for offline (DuckDB) and online (Redis).

Input: events in ARRIVAL order, each with ``event_id`` (unique), ``event_ts`` (event time, epoch
seconds), ``card_id``, ``device_id`` and ``amount_cents``. Deduplication is upstream (silver).

Semantics (pinned; ``reference_features`` below is the executable specification):

- Window of length W for an event at time t: other events with ``t - W < ts < t`` (open on both
  ends). An event exactly W seconds earlier is outside; the event itself is counted once.
- Ties: other events with the same timestamp are never in each other's window, so features do
  not depend on the arrival order of equal timestamps.
- Point in time as of processing: an event sees only events that ARRIVED before it. A late event
  (event time earlier than already-processed events) sees what was there; events processed before
  it never see it. This is exactly what the online store can know, so offline training data
  reproduces serving features (no training/serving skew).
- Allowed lateness: an event whose time is more than ``ALLOWED_LATENESS_SECONDS`` behind the
  watermark (the largest event time processed so far) is dropped: no features, and it never
  enters another event's window. (M2b routes such events to the dead-letter topic.)
- The online store keeps ``RETENTION_SECONDS`` (longest window + allowed lateness) behind the
  watermark, which is enough for every accepted event's windows.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

HOUR = 3600.0
DAY = 86400.0
WINDOW_30D = 30 * DAY
ALLOWED_LATENESS_SECONDS = 6 * 3600
RETENTION_SECONDS = WINDOW_30D + ALLOWED_LATENESS_SECONDS


@dataclass(frozen=True)
class FeatureDef:
    name: str
    window_seconds: float
    description: str


FEATURES = (
    FeatureDef(
        "card_tx_count_1h", HOUR, "payments on the card in the last hour, this one included"
    ),
    FeatureDef(
        "card_tx_count_24h", DAY, "payments on the card in the last 24 hours, this one included"
    ),
    FeatureDef(
        "card_distinct_devices_24h",
        DAY,
        "distinct devices used with the card in the last 24 hours, this payment's device included",
    ),
    FeatureDef(
        "amount_vs_card_median_30d",
        WINDOW_30D,
        "amount divided by the median amount of the card's earlier payments in the last 30 days "
        "(null without history)",
    ),
)
FEATURE_NAMES = tuple(f.name for f in FEATURES)

Features = dict[str, Any]


def check_unique(events: list[dict[str, Any]]) -> None:
    seen: set[str] = set()
    for e in events:
        if e["event_id"] in seen:
            raise ValueError(f"duplicate event_id {e['event_id']!r}: deduplicate upstream")
        seen.add(e["event_id"])


def accepted(events: list[dict[str, Any]]) -> list[bool]:
    """Which events are within the allowed lateness of the watermark when they arrive."""
    out, watermark = [], float("-inf")
    for e in events:
        ts = float(e["event_ts"])
        ok = ts >= watermark - ALLOWED_LATENESS_SECONDS
        out.append(ok)
        if ok:
            watermark = max(watermark, ts)
    return out


def reference_features(events: list[dict[str, Any]]) -> dict[str, Features | None]:
    """Brute-force reference implementation of the definitions (slow; for tests and audits)."""
    check_unique(events)
    out: dict[str, Features | None] = {}
    arrived: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e, ok in zip(events, accepted(events), strict=True):
        if not ok:
            out[e["event_id"]] = None
            continue
        t = float(e["event_ts"])
        prior = arrived[e["card_id"]]

        def window(w: float, t: float = t, prior: list = prior) -> list[dict[str, Any]]:
            return [f for f in prior if t - w < float(f["event_ts"]) < t]

        last_1h, last_24h, last_30d = window(HOUR), window(DAY), window(WINDOW_30D)
        amounts = [f["amount_cents"] for f in last_30d]
        out[e["event_id"]] = {
            "card_tx_count_1h": 1 + len(last_1h),
            "card_tx_count_24h": 1 + len(last_24h),
            "card_distinct_devices_24h": len({f["device_id"] for f in last_24h} | {e["device_id"]}),
            "amount_vs_card_median_30d": (
                float(e["amount_cents"]) / float(statistics.median(amounts)) if amounts else None
            ),
        }
        prior.append(e)
    return out
