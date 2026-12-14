"""Small simulator streams and an in-memory broker for the M2b streaming tests."""

from __future__ import annotations

import pytest

from fraudlab.data.simulator import load_config, simulate

SMALL = {
    "days": 3,
    "entities": {"n_customers": 400, "n_merchants": 100},
    "attacks": {
        "card_testing": {"campaigns": 4},
        "account_takeover": {"incidents": 4},
        "device_ring": {"rings": 1},
        "merchant_collusion": {"merchants": 1},
    },
}


@pytest.fixture(scope="session")
def events():
    return simulate(load_config(overrides=SMALL), seed=11).events


@pytest.fixture
def broker():
    from streaming.broker import InMemoryBroker

    b = InMemoryBroker()
    b.create_topic("transactions", 3)
    b.create_topic("transactions.dlq", 1)
    return b
