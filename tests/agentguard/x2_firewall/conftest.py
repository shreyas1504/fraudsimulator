from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from agentguard import Firewall
from agentguard.sim import Simulator, load_config

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_fixture(name: str) -> list[dict]:
    with gzip.open(FIXTURES / f"{name}.jsonl.gz", "rt") as f:
        return [json.loads(line) for line in f]


@pytest.fixture(scope="session")
def sim():
    return Simulator(load_config(), seed=42)


@pytest.fixture(scope="session")
def benign_sessions(sim):
    return sim.generate(300, benign_only=True)


@pytest.fixture()
def firewall(sim):
    """A fresh default firewall that knows every simulated user's public key."""
    return Firewall.default(keys=sim.key_registry)


def _context_for(session, submission):
    from agentguard.firewall import context_from_event

    return context_from_event(submission.observed_event(), session.observations)


@pytest.fixture(scope="session")
def context_for():
    """context_for(session, submission) -> the firewall's context for that payment."""
    return _context_for


@pytest.fixture(scope="session")
def fixture_rows():
    return load_fixture


class Shop:
    """Signs hand-made intents and carts for one user (rule-level tests)."""

    T0 = 1_767_225_600

    def __init__(self):
        from agentguard.mandate_keys import keypair_from_seed

        self.key = keypair_from_seed(b"\x07" * 32)
        self.keys = {self.key.key_id: self.key.public_bytes}
        self._n = 0

    def _base(self, kind: str, ttl: int) -> dict:
        self._n += 1
        return {
            "schema_version": "1.0",
            "mandate_type": kind,
            "mandate_id": f"{kind[0]}m-{self._n:04d}",
            "user_id": "user-shop",
            "agent_id": "agent-shop",
            "issued_at": self.T0,
            "expires_at": self.T0 + ttl,
            "nonce": f"{self._n:032x}",
            "signature": {"alg": "Ed25519", "key_id": "x", "value": "x"},
        }

    def _signed(self, d: dict):
        from agentguard.mandate_keys import sign_mandate
        from contracts.mandate import mandate_from_dict

        return sign_mandate(mandate_from_dict(d), self.key)

    def intent(self, **kw):
        body = {
            "description": "Buy 1 x Wool socks from a apparel store",
            "max_amount_cents": 5_000,
            "currency": "USD",
            "categories": ["apparel"],
            "merchant_allowlist": ["threadline.example"],
            "cumulative_cap_cents": 20_000,
        }
        body.update(kw)
        body = {k: v for k, v in body.items() if v is not None}
        return self._signed({**self._base("intent", 30 * 86400), "intent": body})

    def cart(self, intent, items=None, merchant="threadline.example", currency="USD", total=None):
        items = items or [
            {
                "sku": "TL-004",
                "name": "Wool socks",
                "category": "apparel",
                "quantity": 1,
                "unit_price_cents": 1499,
            }
        ]
        computed = sum(i["quantity"] * i["unit_price_cents"] for i in items)
        body = {
            "intent_mandate_hash": intent.hash(),
            "merchant_id": merchant,
            "items": items,
            "total_cents": computed if total is None else total,
            "currency": currency,
        }
        return self._signed({**self._base("cart", 900), "cart": body})

    def ctx(self, t: float = 60.0, **kw) -> dict:
        base = {
            "event_ts": self.T0 + t,
            "agent_id": "agent-shop",
            "device_id": "dev-shop",
            "ip": "2001:db8::1",
            "geo": {"country": "US"},
            "observations": [],
        }
        base.update(kw)
        return base


@pytest.fixture()
def shop():
    return Shop()
