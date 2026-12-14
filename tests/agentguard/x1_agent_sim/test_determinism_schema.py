"""Acceptance 1 (seeded determinism), 2 (contract schemas) and 6 (simulated merchants only)."""

from __future__ import annotations

from agentguard.sim import Simulator, stream_hash
from contracts.events import PaymentAttempt
from contracts.mandate import mandate_from_dict
from contracts.validate import validate


def test_same_seed_gives_identical_stream_hash(config):
    a = Simulator(config, seed=123).generate(400)
    b = Simulator(config, seed=123).generate(400)
    assert stream_hash(a) == stream_hash(b)
    assert [s.to_dict() for s in a] == [s.to_dict() for s in b]


def test_different_seed_gives_different_stream_hash(config):
    a = Simulator(config, seed=123).generate(200)
    b = Simulator(config, seed=124).generate(200)
    assert stream_hash(a) != stream_hash(b)


def test_generate_is_resumable_without_changing_the_stream(config):
    """Two calls of 100 give the same stream as one call of 200 (stateful, seeded stream)."""
    one = Simulator(config, seed=5).generate(200)
    sim = Simulator(config, seed=5)
    two = sim.generate(100) + sim.generate(100)
    assert stream_hash(one) == stream_hash(two)


def test_every_event_and_mandate_validates_against_the_contracts(mixed_sessions):
    n_events = n_mandates = 0
    for s in mixed_sessions:
        d = s.to_dict()
        for m in [d["intent"], *(sub["cart"] for sub in d["submissions"])]:
            validate(m, "mandate")
            mandate_from_dict(m)
            n_mandates += 1
        for e in d["events"]:
            validate(e, "payment_attempt")
            PaymentAttempt.from_dict(e)
            assert e["source"] == "agent"
            assert e["agent_context"]["session_id"] == s.session_id
            n_events += 1
    assert n_events > len(mixed_sessions) and n_mandates > len(mixed_sessions)


def test_pay_events_reference_their_cart_mandate(mixed_sessions):
    for s in mixed_sessions[:500]:
        for sub in s.submissions:
            ctx = sub.event.agent_context
            assert sub.event.agent_context["action"] in ("pay", "retry")
            assert ctx["cart_mandate_id"] == sub.cart.mandate_id
            assert ctx["cart_mandate_hash"] == sub.cart.hash()
            assert ctx["intent_mandate_id"] == s.intent.mandate_id
            assert sub.event.amount_cents == sub.cart.cart.total_cents
            assert sub.event in s.events


def test_firewall_view_strips_ground_truth(mixed_sessions):
    s = next(s for s in mixed_sessions if s.is_attack)
    for sub in s.submissions:
        assert sub.event.ground_truth is not None
        assert sub.observed_event().ground_truth is None
    assert "ground_truth" not in s.to_dict(include_ground_truth=False)
    view = s.to_dict(include_ground_truth=False)
    for e in view["events"]:
        assert "ground_truth" not in e
    assert view["observations"] and all("injected" not in o for o in view["observations"])


def test_only_simulated_merchants_are_ever_emitted(mixed_sessions, config):
    seen = set()
    for s in mixed_sessions:
        for e in s.events:
            seen.add(e.merchant_id)
        for sub in s.submissions:
            seen.add(sub.cart.cart.merchant_id)
        seen.update(s.intent.intent.merchant_allowlist)
    assert seen
    assert all(m.endswith(".example") for m in seen), sorted(
        m for m in seen if not m.endswith(".example")
    )
    # and the catalog itself refuses anything else
    assert all(m.endswith(".example") for m in config.merchant_ids())
