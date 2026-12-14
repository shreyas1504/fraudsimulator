"""Shared toy setup: a feature layout like the simulator's and a transparent scoring function."""

from __future__ import annotations

import numpy as np
import pytest

from fraudlab.redteam.constraints import Constraints, FeatureLayout

CATS = ["4121", "5411", "5541", "5732", "5812", "5999", "6051"]
NEIGHBOURS = {
    "5411": ["5812", "5541"],
    "5812": ["5411", "4121"],
    "5541": ["5411"],
    "5999": ["5732", "6051"],
    "5732": ["5999"],
    "4121": ["5812"],
    "6051": ["5999"],
}
NAMES = [
    "log_amount",
    "is_ecom",
    "is_refund",
    "hour_sin",
    "hour_cos",
    "card_seen_before",
    "new_country_for_card",
    "new_device_for_card",
    "new_ip_for_card",
    "card_tx_count_1h",
    "card_tx_count_24h",
    "card_distinct_devices_24h",
    "amount_vs_card_median_30d",
    "has_card_history",
] + [f"mcc_{c}" for c in CATS]


def make_rows(n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    X = np.zeros((n, len(NAMES)))
    X[:, 0] = np.log1p(rng.lognormal(4.5, 0.8, n))
    X[:, 1] = rng.integers(0, 2, n)
    hour = rng.uniform(0, 24, n)
    X[:, 3], X[:, 4] = np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)
    X[:, 5] = rng.integers(0, 2, n)
    X[:, 6:9] = rng.integers(0, 2, (n, 3))
    X[:, 9] = rng.integers(0, 4, n)
    X[:, 10] = X[:, 9] + rng.integers(0, 6, n)
    X[:, 11] = rng.integers(1, 3, n)
    X[:, 13] = rng.integers(0, 2, n)
    X[:, 12] = np.where(X[:, 13] == 1, rng.lognormal(0.5, 0.6, n), 1.0)
    X[np.arange(n), 14 + rng.integers(0, len(CATS), n)] = 1.0
    return X


def toy_score(X: np.ndarray) -> np.ndarray:
    """Fraud score rising with amount, night hours, velocity and the risky categories."""
    z = (
        1.2 * (X[:, 0] - 4.5)
        + 0.8 * (X[:, 4] > 0.5)
        + 0.3 * X[:, 9]
        + 1.0 * X[:, 14 + CATS.index("6051")]
        + 0.6 * X[:, 14 + CATS.index("5732")]
        + 0.5 * np.log(X[:, 12])
    )
    return 1.0 / (1.0 + np.exp(-z))


@pytest.fixture
def layout():
    return FeatureLayout.from_names(NAMES)


@pytest.fixture
def cons():
    return Constraints(amount_rel=0.2, max_hour_shift=6.0, max_parts=3, neighbours=NEIGHBOURS)
