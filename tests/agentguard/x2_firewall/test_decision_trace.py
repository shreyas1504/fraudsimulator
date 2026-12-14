"""Acceptance 4: every decision carries a reason trace naming the layer that fired, and the
expected-cost policy picks the cheapest action."""

from __future__ import annotations

import pytest

from agentguard.decision import CostPolicy
from contracts.policy import Action, CostConfig
from contracts.validate import validate

COST = CostConfig(review_cost=1.0, friction_cost=2.0, decline_cost=25.0, step_up_catch_rate=0.95)


def test_policy_picks_the_lowest_expected_cost_action():
    pol = CostPolicy(COST)
    assert pol.decide(0.0005, 2_000, {}).action is Action.APPROVE
    assert pol.decide(0.30, 20_000, {}).action is Action.STEP_UP
    assert pol.decide(0.99, 20_000, {}).action is Action.DECLINE
    d = pol.decide(0.30, 20_000, {})
    costs = d.expected_cost
    assert costs[d.action.value] == min(costs.values())
    assert costs["approve"] == pytest.approx(0.30 * 200.0)


def test_floor_from_a_rule_overrides_a_cheaper_action():
    pol = CostPolicy(COST)
    assert pol.decide(0.0, 100, {"floor": Action.STEP_UP}).action is Action.STEP_UP
    assert pol.decide(0.0, 100, {"floor": Action.DECLINE}).action is Action.DECLINE


def test_min_step_up_probability_keeps_low_scores_approved():
    pol = CostPolicy(COST, min_step_up_probability=0.5)
    assert pol.decide(0.30, 20_000, {}).action is Action.APPROVE
    assert pol.decide(0.30, 20_000, {"floor": Action.STEP_UP}).action is Action.STEP_UP


def test_policy_is_pure_and_deterministic():
    pol = CostPolicy(COST)
    a = pol.decide(0.2, 12_345, {}).to_dict()
    b = pol.decide(0.2, 12_345, {}).to_dict()
    assert a == b


def test_every_action_has_a_valid_non_empty_trace_naming_a_layer(sim, context_for):
    from agentguard import Firewall
    from agentguard.sim import Simulator

    seen = {}
    other = Simulator(sim.config, seed=8)
    stream = other.generate(400)
    firewall = Firewall.default(keys=other.key_registry)  # the stream's own users
    for s in stream:
        for sub in s.submissions:
            d = firewall.check(s.intent, sub.cart, context_for(s, sub))
            validate(d.to_dict(), "decision_policy")
            assert d.reasons, d
            layers = {r.layer for r in d.reasons}
            assert layers & {"L1", "L2", "L3", "L4"}
            if d.action is not Action.APPROVE:
                first = d.reasons[0]
                assert first.layer in {"L1", "L2", "L3", "L4"} and not first.rule.endswith("_ok")
            seen.setdefault(d.action, d)
    assert set(seen) == {Action.APPROVE, Action.STEP_UP, Action.DECLINE}


def test_decisions_carry_latency_and_policy_version(firewall, benign_sessions, context_for):
    s = benign_sessions[10]
    d = firewall.check(s.intent, s.submissions[0].cart, context_for(s, s.submissions[0]))
    assert d.latency_ms is not None and d.latency_ms >= 0
    assert d.policy_version
