"""Queue orderings (lower key is reviewed first; ties fall back to arrival order).

- ``fifo``: oldest alert first.
- ``probability``: highest fraud probability first.
- ``expected_loss``: highest expected dollar loss ``p * amount`` first.
"""

from __future__ import annotations

import numpy as np

POLICIES = ("fifo", "probability", "expected_loss")


def priority_keys(
    policy: str, arrival: np.ndarray, p: np.ndarray, amount: np.ndarray
) -> np.ndarray:
    if policy == "fifo":
        return np.asarray(arrival, float)
    if policy == "probability":
        return -np.asarray(p, float)
    if policy == "expected_loss":
        return -(np.asarray(p, float) * np.asarray(amount, float))
    raise KeyError(f"unknown queue policy {policy!r}; known: {', '.join(POLICIES)}")
