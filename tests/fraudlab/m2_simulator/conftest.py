"""A small, fast simulator config shared by the M2 tests."""

from __future__ import annotations

import pytest
from fraudlab.data.simulator import load_config, simulate

SMALL = {
    "days": 7,
    "entities": {"n_customers": 600, "n_merchants": 120},
    "attacks": {
        "card_testing": {"campaigns": 12},
        "account_takeover": {"incidents": 12},
        "device_ring": {"rings": 4},
        "merchant_collusion": {"merchants": 2},
    },
}


@pytest.fixture(scope="session")
def cfg():
    return load_config(overrides=SMALL)


@pytest.fixture(scope="session")
def sim(cfg):
    return simulate(cfg, seed=42)
