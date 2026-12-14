"""Arrival order for replaying a simulated stream: most events arrive on time, some late (within
the allowed lateness) and a few too late (beyond it), as M2b's producer will inject."""

from __future__ import annotations

from typing import Any

import numpy as np

from fraudlab.features.definitions import ALLOWED_LATENESS_SECONDS


def arrival_order(
    events: list[dict[str, Any]],
    seed: int = 42,
    late_fraction: float = 0.02,
    too_late_fraction: float = 0.001,
    max_late_seconds: float = 0.95 * ALLOWED_LATENESS_SECONDS,
) -> list[dict[str, Any]]:
    """Events reordered by arrival time = event time + delay (stable on ties)."""
    rng = np.random.default_rng(seed)
    ts = np.array([float(e["event_ts"]) for e in events])
    n = len(events)
    delay = np.zeros(n)
    u = rng.random(n)
    late = u < late_fraction
    too_late = (u >= late_fraction) & (u < late_fraction + too_late_fraction)
    delay[late] = rng.uniform(1.0, max_late_seconds, late.sum())
    delay[too_late] = rng.uniform(
        1.2 * ALLOWED_LATENESS_SECONDS, 2.0 * ALLOWED_LATENESS_SECONDS, too_late.sum()
    )
    order = np.lexsort((np.arange(n), ts + delay))
    return [events[i] for i in order]
