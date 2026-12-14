"""Acceptance 1 and 3: expected-cost properties, lowest-cost choice, never worse than one threshold."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from contracts.policy import Action, CostConfig, Decision, DecisionPolicy
from fraudlab.decision.costs import (
    ACTIONS,
    expected_costs,
    load_costs,
    realized_costs,
)
from fraudlab.decision.policy import (
    ThreeWayPolicy,
    best_single_threshold,
    search_three_way,
)

COST = CostConfig(review_cost=1.0, friction_cost=2.0, decline_cost=25.0, step_up_catch_rate=0.95)

costs_st = st.builds(
    CostConfig,
    review_cost=st.floats(0, 20),
    friction_cost=st.floats(0, 20),
    decline_cost=st.floats(0.01, 100),
    step_up_catch_rate=st.floats(0, 1),
)


@settings(max_examples=200, deadline=None)
@given(
    cost=costs_st,
    amount=st.floats(0.01, 5000),
    p1=st.floats(0, 1),
    p2=st.floats(0, 1),
)
def test_expected_costs_move_the_right_way_as_fraud_probability_rises(cost, amount, p1, p2):
    lo, hi = sorted((p1, p2))
    a, b = (
        expected_costs(np.array([lo]), np.array([amount]), cost),
        expected_costs(np.array([hi]), np.array([amount]), cost),
    )
    assert b["approve"][0] >= a["approve"][0] - 1e-9  # approving gets costlier
    assert b["decline"][0] <= a["decline"][0] + 1e-9  # declining gets cheaper
    slope = (1 - cost.step_up_catch_rate) * amount - cost.friction_cost
    assert (b["step_up"][0] - a["step_up"][0]) == pytest.approx(slope * (hi - lo), abs=1e-6)
    zero = expected_costs(np.array([0.0]), np.array([amount]), cost)
    assert zero["approve"][0] == 0.0  # a sure-good payment costs nothing to approve
    one = expected_costs(np.array([1.0]), np.array([amount]), cost)
    assert one["decline"][0] == 0.0  # a sure fraud costs nothing to decline


@settings(max_examples=200, deadline=None)
@given(cost=costs_st, amount=st.integers(1, 500_000), p=st.floats(0, 1))
def test_policy_picks_the_lowest_expected_cost_action(cost, amount, p):
    pol = ThreeWayPolicy(cost)
    d = pol.decide(p, amount, {})
    assert isinstance(d, Decision)
    ec = d.expected_cost
    assert ec[d.action.value] == pytest.approx(min(ec.values()))
    assert set(ec) == set(ACTIONS)


def test_policy_implements_the_decision_policy_contract_with_reasons():
    pol = ThreeWayPolicy(COST)
    assert isinstance(pol, DecisionPolicy)
    d = pol.decide(0.9, 100_00, {})  # approve 90, step-up 5.7, decline 2.5
    assert d.action == Action.DECLINE
    assert d.reasons and d.reasons[0].layer == "cost_policy"
    assert d.policy_version
    assert pol.decide(0.0001, 20_00, {}).action == Action.APPROVE
    # middle band: risky enough to check, too cheap to decline
    assert pol.decide(0.05, 300_00, {}).action == Action.STEP_UP


def test_vectorized_actions_match_decide():
    rng = np.random.default_rng(0)
    p = rng.random(500) ** 3
    amount = rng.lognormal(4, 1.2, 500)
    for pol in (
        ThreeWayPolicy(COST),
        ThreeWayPolicy(COST, mode="thresholds", t_step=0.02, t_decline=0.3),
    ):
        acts = pol.actions(p, amount)
        for i in range(0, 500, 7):
            assert pol.decide(p[i], round(amount[i] * 100), {}).action.value == ACTIONS[acts[i]]


def test_threshold_mode_validates_its_cutoffs():
    with pytest.raises(ValueError):
        ThreeWayPolicy(COST, mode="thresholds", t_step=0.5, t_decline=0.2)
    with pytest.raises(ValueError):
        ThreeWayPolicy(COST, mode="nope")


def test_realized_costs_hand_example():
    y = np.array([1, 0, 1, 0, 1, 0])
    a = np.array([100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
    acts = np.array([0, 0, 1, 1, 2, 2])  # approve, approve, step, step, decline, decline
    np.testing.assert_allclose(
        realized_costs(acts, y, a, COST), [100.0, 0.0, 1.0 + 5.0, 1.0 + 2.0, 0.0, 25.0]
    )


def test_three_way_search_is_never_worse_than_the_best_single_threshold_on_validation():
    rng = np.random.default_rng(1)
    for _ in range(5):
        n = 4000
        y = (rng.random(n) < 0.03).astype(int)
        p = np.clip(0.03 + 0.4 * y * rng.random(n) + 0.05 * rng.normal(size=n), 0, 1)
        a = rng.lognormal(4, 1.0, n)
        t, single_cost = best_single_threshold(y, p, a, COST)
        pol, info = search_three_way(y, p, a, COST, single_threshold=t)
        three_cost = realized_costs(pol.actions(p, a), y, a, COST).sum()
        assert three_cost <= single_cost + 1e-6
        assert info["validation_cost"] == pytest.approx(three_cost)
        assert info["chosen"] in ("expected_cost", "thresholds")


def test_best_single_threshold_matches_brute_force():
    rng = np.random.default_rng(2)
    y = (rng.random(300) < 0.1).astype(int)
    p = np.round(rng.random(300), 2)
    a = rng.lognormal(3, 1, 300)
    _, cost = best_single_threshold(y, p, a, COST)
    brute = min(
        realized_costs(np.where(p >= c, 2, 0), y, a, COST).sum() for c in [*np.unique(p), np.inf]
    )
    assert cost == pytest.approx(brute)


def test_costs_load_from_the_committed_config():
    c = load_costs()
    assert isinstance(c, CostConfig)
    assert (c.review_cost, c.friction_cost, c.decline_cost, c.step_up_catch_rate) == (
        1.0,
        2.0,
        25.0,
        0.95,
    )
