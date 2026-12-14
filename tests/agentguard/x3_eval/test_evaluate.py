"""Calibration on the calibration split and the L4 fit on the development split."""

from __future__ import annotations

import random

import numpy as np
import pytest

from agentguard.bench.evaluate import (
    actions_at,
    benign_confirmation_rate,
    calibrate,
    first_within_budget,
    fit_l4,
    offline_actions,
    policy_doc,
    run_split,
    threshold_candidates,
)
from agentguard.decision import CostPolicy
from agentguard.layers.l2_policy import load_policy
from contracts.policy import Action, CostConfig

COST = CostConfig(1.0, 2.0, 25.0, 0.95)


def test_offline_actions_reproduce_the_cost_policy_at_any_threshold():
    rng = random.Random(7)
    inputs = [
        (rng.random() ** 3, rng.randint(100, 90000), rng.choice([None, Action.STEP_UP, None]))
        for _ in range(400)
    ]
    p, low, high = offline_actions(inputs, CostPolicy(COST))
    for t in (0.0, 0.01, 0.2, 0.7, 1.01):
        real = CostPolicy(COST, min_step_up_probability=t)
        want = [real.decide(pi, a, {"floor": f}).action.value for pi, a, f in inputs]
        assert actions_at(p, low, high, t) == want


def test_the_lowest_threshold_within_the_budget_is_chosen():
    # 1,000 benign payments with probabilities 0..0.999; the cost policy steps up from p ~ 0.05
    p = np.arange(1000) / 1000.0
    inputs = [(x, 5000, None) for x in p]
    pp, low, high = offline_actions(inputs, CostPolicy(COST))
    benign = np.ones(1000, dtype=bool)
    sess = np.array([f"s{i}" for i in range(1000)])
    t, rate = first_within_budget(pp, low, high, benign, sess, 2.0, resamples=100)
    assert rate <= 2.0
    acts = actions_at(pp, low, high, t)
    assert benign_confirmation_rate(acts, benign) == rate
    lower = [c for c in threshold_candidates(pp, benign) if c < t]
    assert all(benign_confirmation_rate(actions_at(pp, low, high, c), benign) > 2.0 for c in lower)


def test_rule_floors_alone_over_budget_give_no_threshold():
    inputs = [(0.0, 100, Action.STEP_UP)] * 10 + [(0.0, 100, None)] * 990
    p, low, high = offline_actions(inputs, CostPolicy(COST))
    benign = np.ones(1000, dtype=bool)
    sess = np.array([f"s{i}" for i in range(1000)])
    assert first_within_budget(p, low, high, benign, sess, 2.0, resamples=50) is None


def test_l4_fit_needs_both_classes_and_learns_a_separating_direction():
    rng = np.random.default_rng(1)
    X = rng.random((400, 12))
    y = (X[:, 0] > 0.8).astype(int)
    m = fit_l4(X, y)
    assert m.weights()["new_device"] > 0  # feature 0 drives the label
    with pytest.raises(ValueError):
        fit_l4(X, np.zeros(400, dtype=int))


def test_calibration_runs_on_the_given_split_and_reports_the_budget(small_splits):
    doc = load_policy("configs/agentguard/policy.yaml")
    cal = calibrate(small_splits["cal"], doc, ["L1", "L2", "L3", "L4"], 2.0, resamples=50)
    assert cal.tried or not cal.budget_met
    if cal.budget_met:
        assert cal.confirmed_rate <= 2.0
        real = run_split(small_splits["cal"], policy_doc(doc, threshold=cal.threshold), ["L2"])
        assert len(real.actions) == len(small_splits["cal"].payments())


def test_runs_record_policy_inputs_features_and_latency(small_splits):
    doc = load_policy("configs/agentguard/policy.yaml")
    r = run_split(small_splits["dev"], doc, ["L1", "L2", "L3", "L4"], record=True, features=True)
    n = len(small_splits["dev"].payments())
    assert len(r.actions) == len(r.latency_ms) == len(r.inputs) == n
    idx = [k for k, _ in r.features]
    assert idx == sorted(set(idx)) and 0 < len(idx) < n  # L1 failures never reach L4
    assert all(len(f) == 12 for _, f in r.features)
    only = run_split(small_splits["dev"], doc, ["L4"], features=True)
    assert [k for k, _ in only.features] == list(range(n))
    assert len(r.decisions(small_splits["dev"].payments())) == n
