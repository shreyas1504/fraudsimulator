"""Acceptance 2-3: one crypto and policy suite, run identically against every adapter."""

from __future__ import annotations

import copy

import pytest
from agentguard.adapters import ADAPTERS

from agentguard import Firewall, context_from_event
from contracts.mandate import UnknownSchemaVersion, UnsupportedAlgorithm
from contracts.policy import Action


def _check(fw, adapter, s, sub, intent_native=None, cart_native=None):
    i = adapter.from_native(intent_native or adapter.to_native(s.intent))
    c = adapter.from_native(cart_native or adapter.to_native(sub.cart))
    return fw.check(i, c, context_from_event(sub.observed_event(), s.observations))


@pytest.fixture()
def fw(sim):
    return Firewall.from_policy(None, keys=sim.key_registry, layers=("L1", "L2", "L3"))


def test_valid_mandates_pass_crypto_through_the_adapter(adapter, sim, benign, fw):
    for s in benign[:10]:
        for sub in s.submissions[:1]:
            d = _check(fw, adapter, s, sub)
            assert not any(r.layer == "L1" and not r.rule.endswith("_ok") for r in d.reasons)


def test_adapter_and_canonical_paths_give_the_same_decisions(adapter, sim, benign):
    direct = Firewall.from_policy(None, keys=sim.key_registry, layers=("L1", "L2", "L3"))
    via = Firewall.from_policy(None, keys=sim.key_registry, layers=("L1", "L2", "L3"))
    for s in benign[:10]:
        sub = s.submissions[0]
        ctx = context_from_event(sub.observed_event(), s.observations)
        a = direct.check(s.intent, sub.cart, ctx)
        b = _check(via, adapter, s, sub)
        assert a.action == b.action and a.probability == b.probability


def test_tampering_with_the_native_amount_is_caught_by_l1(adapter, benign, fw):
    s = benign[0]
    sub = s.submissions[0]
    native = adapter.tamper_amount(adapter.to_native(sub.cart), +500)
    d = _check(fw, adapter, s, sub, cart_native=native)
    assert d.action is Action.DECLINE
    assert any(r.layer == "L1" and r.rule == "bad_signature" for r in d.reasons)


def test_replaying_a_native_cart_is_caught(adapter, benign, fw):
    s = benign[1]
    sub = s.submissions[0]
    first = _check(fw, adapter, s, sub)
    again = _check(fw, adapter, s, sub)
    assert first.action is not Action.DECLINE or not any(r.rule == "replay" for r in first.reasons)
    assert again.action is Action.DECLINE and any(r.rule == "replay" for r in again.reasons)


def test_policy_ceiling_applies_to_carts_from_every_protocol(adapter, sim, benign):
    fw = Firewall.from_policy(None, keys=sim.key_registry, layers=("L2",))
    s = benign[2]
    sub = s.submissions[0]
    native = adapter.tamper_amount(adapter.to_native(sub.cart), s.intent.intent.max_amount_cents)
    d = _check(fw, adapter, s, sub, cart_native=native)
    assert d.action is Action.DECLINE
    assert any(r.layer == "L2" and r.rule == "per_payment_limit" for r in d.reasons)


def test_unknown_schema_version_is_rejected_cleanly(adapter, benign):
    native = adapter.set_meta(adapter.to_native(benign[0].intent), schema_version="9.9")
    with pytest.raises(UnknownSchemaVersion):
        adapter.from_native(native)


def test_unsupported_algorithm_is_rejected_cleanly(adapter, benign):
    native = adapter.set_meta(adapter.to_native(benign[0].intent), alg="RS256")
    with pytest.raises(UnsupportedAlgorithm):
        adapter.from_native(native)


def test_malformed_native_payloads_raise_value_errors_not_crashes(adapter, benign):
    native = adapter.to_native(benign[0].submissions[0].cart)
    for broken in ({}, {"x": 1}, adapter.drop_signature(copy.deepcopy(native))):
        with pytest.raises(ValueError):
            adapter.from_native(broken)


def test_every_adapter_is_registered_once(adapter):
    assert ADAPTERS[adapter.PROTOCOL] is adapter
    assert set(ADAPTERS) == {"ap2", "x402", "acp"}
