"""Acceptance 1: the same canonical Mandate round-trips through every adapter."""

from __future__ import annotations

import dataclasses
import random

from agentguard.adapters import ADAPTERS
from hypothesis import given, settings
from hypothesis import strategies as st

from agentguard.sim import Simulator, load_config

SIM = Simulator(load_config(), seed=99)
POOL = [s for s in SIM.generate(40, benign_only=True) if s.submissions]
POOL += [
    s
    for k in ("prompt_injection", "scope_creep_split", "hijacked_credentials")
    for s in SIM.generate(5, attack_type=k)
]


def _mutate(m, rng: random.Random):
    """Vary fields the simulator keeps fixed, so the property covers more of the schema."""
    if m.intent is not None:
        i = dataclasses.replace(
            m.intent,
            max_amount_cents=rng.randint(1, 10**9),
            cumulative_cap_cents=rng.choice([None, rng.randint(1, 10**9)]),
            max_payments=rng.choice([None, rng.randint(1, 50)]),
        )
        return dataclasses.replace(m, intent=i, nonce=f"n{rng.getrandbits(64):x}")
    return dataclasses.replace(
        m, issued_at=rng.randint(0, 2**31), nonce=f"n{rng.getrandbits(64):x}"
    )


@settings(max_examples=60, deadline=None)
@given(st.sampled_from(sorted(ADAPTERS)), st.integers(0, len(POOL) - 1), st.integers(0, 2**32))
def test_canonical_mandates_round_trip_through_every_adapter(name, k, seed):
    a = ADAPTERS[name]
    s = POOL[k]
    rng = random.Random(seed)
    for m in (s.intent, *(x.cart for x in s.submissions)):
        for v in (m, _mutate(m, rng)):
            native = a.to_native(v)
            back = a.from_native(native)
            assert back == v
            assert back.hash() == v.hash() and back.signing_bytes() == v.signing_bytes()


def test_native_payloads_are_json_and_do_not_alias_the_canonical_dict(adapter, benign):
    import json

    m = benign[0].submissions[0].cart
    native = adapter.to_native(m)
    assert json.loads(json.dumps(native)) == native
    native_again = adapter.to_native(m)
    assert native == native_again and native is not native_again
