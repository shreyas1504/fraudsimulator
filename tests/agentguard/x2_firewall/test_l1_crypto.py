"""Acceptance 1: signature, replay, expiry and hash binding (Hypothesis property tests)."""

from __future__ import annotations

import copy
import dataclasses

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from agentguard import Firewall
from agentguard.layers.l1_crypto import CryptoLayer
from agentguard.sim import Simulator
from contracts.policy import Action

# every field a signature covers, as a path into the mandate dict
INTENT_FIELDS = [
    ("mandate_id",),
    ("user_id",),
    ("agent_id",),
    ("issued_at",),
    ("expires_at",),
    ("nonce",),
    ("intent", "description"),
    ("intent", "max_amount_cents"),
    ("intent", "currency"),
    ("intent", "categories"),
    ("intent", "merchant_allowlist"),
    ("intent", "cumulative_cap_cents"),
    ("signature", "value"),
    ("signature", "key_id"),
]
CART_FIELDS = [
    ("mandate_id",),
    ("user_id",),
    ("agent_id",),
    ("issued_at",),
    ("expires_at",),
    ("nonce",),
    ("cart", "intent_mandate_hash"),
    ("cart", "merchant_id"),
    ("cart", "total_cents"),
    ("cart", "currency"),
    ("cart", "items"),
    ("signature", "value"),
    ("signature", "key_id"),
]


def mutate(value, draw_int: int):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1 + draw_int % 1000
    if isinstance(value, str):
        if len(value) == 64 and all(c in "0123456789abcdef" for c in value):  # a hash
            return ("0" if value[0] != "0" else "1") + value[1:]
        return value[:-1] + ("A" if not value.endswith("A") else "B")
    if isinstance(value, list):
        if value and isinstance(value[0], dict):  # cart items: bump a quantity
            out = copy.deepcopy(value)
            out[0]["quantity"] += 1
            return out
        return [*value, "extra.example"]
    raise TypeError(type(value))


def set_path(d: dict, path: tuple, value) -> None:
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value


def get_path(d: dict, path: tuple):
    for k in path:
        d = d[k]
    return d


def l1_firewall(sim):
    return Firewall.default(keys=sim.key_registry, layers=("L1",))


@settings(
    max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(data=st.data())
def test_any_single_field_mutation_is_declined_by_l1(sim, benign_sessions, data, context_for):
    s = data.draw(st.sampled_from(benign_sessions))
    sub = s.submissions[0]
    which = data.draw(st.sampled_from(["intent", "cart"]))
    fields = INTENT_FIELDS if which == "intent" else CART_FIELDS
    path = data.draw(st.sampled_from(fields))
    intent, cart = s.intent.to_dict(), sub.cart.to_dict()
    target = intent if which == "intent" else cart
    try:
        old = get_path(target, path)
    except KeyError:
        return  # optional field absent on this mandate
    set_path(target, path, mutate(old, data.draw(st.integers(0, 10_000))))
    fw = l1_firewall(sim)
    d = fw.check(intent, cart, context_for(s, sub))
    assert d.action is Action.DECLINE, (which, path)
    assert d.reasons[0].layer == "L1"


def test_untouched_valid_mandates_are_accepted_by_l1(sim, benign_sessions, context_for):
    fw = l1_firewall(sim)
    for s in benign_sessions:
        for sub in s.submissions:
            d = fw.check(s.intent, sub.cart, context_for(s, sub))
            assert d.action is Action.APPROVE, [r.to_dict() for r in d.reasons]


def test_replayed_cart_nonce_is_declined(sim, benign_sessions, context_for):
    fw = l1_firewall(sim)
    s = benign_sessions[0]
    sub = s.submissions[0]
    ctx = context_for(s, sub)
    assert fw.check(s.intent, sub.cart, ctx).action is Action.APPROVE
    again = fw.check(s.intent, sub.cart, {**ctx, "event_ts": ctx["event_ts"] + 5})
    assert again.action is Action.DECLINE
    assert again.reasons[0].rule == "replay"


def test_expired_and_not_yet_valid_mandates_are_declined(sim, benign_sessions, context_for):
    s = benign_sessions[1]
    sub = s.submissions[0]
    ctx = context_for(s, sub)
    late = l1_firewall(sim).check(s.intent, sub.cart, {**ctx, "event_ts": sub.cart.expires_at + 1})
    assert late.action is Action.DECLINE and late.reasons[0].rule == "expired"
    early_ts = sub.cart.issued_at - 3600
    early = l1_firewall(sim).check(s.intent, sub.cart, {**ctx, "event_ts": early_ts})
    assert early.action is Action.DECLINE and early.reasons[0].rule == "not_yet_valid"


def test_cart_bound_to_a_different_intent_is_declined(sim, benign_sessions, context_for):
    a, b = benign_sessions[2], benign_sessions[3]
    d = l1_firewall(sim).check(b.intent, a.submissions[0].cart, context_for(a, a.submissions[0]))
    assert d.action is Action.DECLINE
    assert {r.rule for r in d.reasons} & {"intent_binding", "user_mismatch"}


def test_unknown_key_and_malformed_mandates_are_declined_not_raised(
    sim, benign_sessions, context_for
):
    s = benign_sessions[4]
    sub = s.submissions[0]
    ctx = context_for(s, sub)
    nokeys = Firewall.default(keys={}, layers=("L1",))
    d = nokeys.check(s.intent, sub.cart, ctx)
    assert d.action is Action.DECLINE and d.reasons[0].rule == "unknown_key"
    broken = s.intent.to_dict()
    del broken["nonce"]
    d = l1_firewall(sim).check(broken, sub.cart.to_dict(), ctx)
    assert d.action is Action.DECLINE and d.reasons[0].rule == "malformed"
    d = l1_firewall(sim).check({"schema_version": "9.9"}, sub.cart.to_dict(), ctx)
    assert d.action is Action.DECLINE and d.reasons[0].rule == "malformed"


def test_key_registered_to_another_user_is_declined(sim, benign_sessions, context_for):
    s = benign_sessions[5]
    sub = s.submissions[0]
    other = next(u for u in sim.users.values() if u.user_id != s.user_id)
    layer = CryptoLayer(keys=sim.key_registry, key_owners={s.user_key_id: other.user_id})
    fw = Firewall(layers=[layer])
    d = fw.check(s.intent, sub.cart, context_for(s, sub))
    assert d.action is Action.DECLINE and d.reasons[0].rule == "key_owner"


def test_tampering_attacks_from_the_simulator_never_pass_l1(sim, context_for):
    other = Simulator(sim.config, seed=77)
    fw = l1_firewall(other)
    for s in other.generate(60, attack_type="mandate_tampering"):
        sub = next(x for x in s.submissions if x.event.ground_truth["is_fraud"])
        assert fw.check(s.intent, sub.cart, context_for(s, sub)).action is Action.DECLINE


def test_mandate_objects_and_dicts_give_the_same_decision(sim, benign_sessions, context_for):
    s = benign_sessions[6]
    sub = s.submissions[0]
    ctx = context_for(s, sub)
    a = l1_firewall(sim).check(s.intent, sub.cart, ctx)
    b = l1_firewall(sim).check(s.intent.to_dict(), sub.cart.to_dict(), ctx)
    assert a.action == b.action and [r.rule for r in a.reasons] == [r.rule for r in b.reasons]
    assert dataclasses.asdict(a)["action"] == dataclasses.asdict(b)["action"]
