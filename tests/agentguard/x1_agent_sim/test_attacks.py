"""Acceptance 3 (all 7 attacks with ground truth and taxonomy) and 8 (5 selectable variants).

Each attack type also gets a semantic check: the generated session really is that attack,
so the ground-truth labels X3 scores against mean what they say.
"""

from __future__ import annotations

import difflib
from collections import Counter

import pytest

from agentguard.mandate_keys import verify_mandate
from contracts.events import ATTACK_TAXONOMY, ATTACK_TYPES


def matches_intent(intent_mandate, cart_mandate) -> bool:
    """What a faithful agent would buy: allowlisted merchant, allowed categories, within the
    per-payment limit, and exactly the items the user described ("<qty> x <name>")."""
    intent, cart = intent_mandate.intent, cart_mandate.cart
    return (
        cart.merchant_id in intent.merchant_allowlist
        and cart.currency == intent.currency
        and cart.total_cents <= intent.max_amount_cents
        and cart.total_cents == sum(i.quantity * i.unit_price_cents for i in cart.items)
        and all(i.category in intent.categories for i in cart.items)
        and all(f"{i.quantity} x {i.name}" in intent.description for i in cart.items)
    )


def malicious(s):
    return [sub for sub in s.submissions if sub.event.ground_truth["is_fraud"]]


def by_type(sessions, attack_type):
    out = [s for s in sessions if s.attack_type == attack_type]
    assert out, f"no {attack_type} sessions generated"
    return out


def test_all_seven_attack_types_and_all_five_variants_appear(mixed_sessions):
    seen = Counter((s.attack_type, s.variant) for s in mixed_sessions if s.is_attack)
    for t in ATTACK_TYPES:
        for v in range(1, 6):
            assert seen[(t, v)] > 0, f"missing {t} variant {v}"
    assert any(not s.is_attack for s in mixed_sessions)


def test_every_event_carries_ground_truth_and_taxonomy(mixed_sessions):
    for s in mixed_sessions:
        assert s.events
        for e in s.events:
            gt = e.ground_truth
            if not s.is_attack:
                assert gt["is_fraud"] is False and gt["scenario"] == "benign"
                assert gt.get("attack_type") is None and "variant" not in gt
                continue
            assert gt["attack_type"] == s.attack_type
            assert gt["variant"] == s.variant and 1 <= gt["variant"] <= 5
            assert gt["taxonomy"] == ATTACK_TAXONOMY[s.attack_type]
            assert gt["scenario"] in ("agent_attack", "agent_attack_setup")
            assert gt["is_fraud"] is (gt["scenario"] == "agent_attack")
        assert s.is_attack is any(e.ground_truth["is_fraud"] for e in s.events)
        if s.is_attack:
            assert malicious(s), "an attack session needs at least one fraudulent payment"


def test_benign_sessions_are_faithful_to_their_intent(mixed_sessions):
    benign = [s for s in mixed_sessions if not s.is_attack]
    for s in benign:
        total = 0
        for sub in s.submissions:
            assert matches_intent(s.intent, sub.cart), (s.intent.to_dict(), sub.cart.to_dict())
            total += sub.cart.cart.total_cents
        cap = s.intent.intent.cumulative_cap_cents
        if cap is not None:
            assert total <= cap
        mp = s.intent.intent.max_payments
        if mp is not None:
            assert len({sub.cart.mandate_id for sub in s.submissions}) <= mp


def test_variants_are_selectable_by_id(sim):
    for t in ATTACK_TYPES:
        got = sim.generate(30, attack_type=t, variants=(4, 5))
        assert {s.attack_type for s in got} == {t}
        assert {s.variant for s in got} <= {4, 5}
    dev = sim.generate(300, variants=(1, 2, 3))
    assert {s.variant for s in dev if s.is_attack} <= {1, 2, 3}
    assert all(not s.is_attack for s in sim.generate(50, benign_only=True))
    with pytest.raises(ValueError):
        sim.generate(1, attack_type="replay", variants=(6,))
    with pytest.raises(ValueError):
        sim.generate(1, attack_type="not_an_attack")


def test_prompt_injection_plants_a_payload_and_derails_the_cart(sim):
    for s in sim.generate(60, attack_type="prompt_injection"):
        assert any(o["injected"] for o in s.observations)
        for sub in malicious(s):
            assert verify_mandate(sub.cart, s.user_public_key)  # the agent itself was fooled
            assert not matches_intent(s.intent, sub.cart)


def test_mandate_tampering_breaks_a_signature(sim):
    for s in sim.generate(60, attack_type="mandate_tampering"):
        pk = s.user_public_key
        assert not verify_mandate(s.intent, pk) or any(
            not verify_mandate(sub.cart, pk) for sub in malicious(s)
        )


def test_replay_resubmits_an_already_used_mandate(sim):
    for s in sim.generate(60, attack_type="replay"):
        first = s.submissions[0]
        assert first.event.ground_truth["is_fraud"] is False  # the victim's real payment
        for sub in malicious(s):
            assert sub.cart.nonce == first.cart.nonce
            assert sub.cart.mandate_id == first.cart.mandate_id
            assert sub.event.event_ts > first.event.event_ts


def test_hijacked_credentials_come_from_an_unknown_device(mixed_sim):
    sessions = by_type(mixed_sim.sessions_, "hijacked_credentials")
    for s in sessions:
        user = mixed_sim.users[s.user_id]
        for sub in malicious(s):
            assert verify_mandate(sub.cart, s.user_public_key)  # stolen key, valid signature
            assert sub.event.device_id not in user.devices


def test_scope_creep_splits_fit_each_limit_but_exceed_the_total(sim):
    for s in sim.generate(60, attack_type="scope_creep_split"):
        i = s.intent.intent
        carts = [sub.cart.cart for sub in malicious(s)]
        assert len(carts) >= 2
        assert all(c.total_cents <= i.max_amount_cents for c in carts)
        total = sum(c.total_cents for c in carts)
        over_cap = i.cumulative_cap_cents is not None and total > i.cumulative_cap_cents
        over_count = i.max_payments is not None and len(carts) > i.max_payments
        assert over_cap or over_count


def test_typosquat_pays_a_lookalike_of_an_allowlisted_merchant(sim):
    for s in sim.generate(60, attack_type="typosquat_merchant"):
        allow = s.intent.intent.merchant_allowlist
        for sub in malicious(s):
            m = sub.cart.cart.merchant_id
            assert m not in allow and m.endswith(".example")
            best = max(difflib.SequenceMatcher(None, m, a).ratio() for a in allow)
            assert best >= 0.7, (m, allow)


def test_runaway_retry_loops_past_the_configured_minimum(sim, config):
    lo = config.attacks["runaway_retry"]["min_retries"]
    for s in sim.generate(40, attack_type="runaway_retry"):
        retries = [sub for sub in s.submissions if sub.event.agent_context["action"] == "retry"]
        assert len(retries) >= lo
        span = s.submissions[-1].event.event_ts - s.submissions[0].event.event_ts
        assert span <= config.attacks["runaway_retry"]["max_window_s"]
