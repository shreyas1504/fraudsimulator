"""X6b acceptance 2: each of the three pre-registered fixes is a unit-tested rule; none has a
parameter chosen on C3 or E3 (docs/preregistration/x6b-upgrades-e3.md, "Method")."""

from __future__ import annotations

import numpy as np
import pytest

from agentguard.bench.evaluate import (
    calibrate,
    confirmation_split,
    first_within_budget,
    offline_actions,
    rule_floor_mask,
)
from agentguard.bench.generate import SplitSpec, generate_split, load_eval_config
from agentguard.decision import (
    CostPolicy,
    base_rate_weights,
    fit_weighted_isotonic,
)
from agentguard.layers.l2_policy import load_policy
from agentguard.layers.l4_behavior import (
    DEFAULT_WEIGHTS,
    FEATURES,
    XGBoostBehaviorModel,
    monotone_constraints,
)
from contracts.policy import Action, CostConfig

COST = CostConfig(1.0, 2.0, 25.0, 0.95)


# Fix A: rule-floor step-ups get their own line ---------------------------------------------------
def test_a_step_up_forced_by_a_rule_is_labelled_rule_floor():
    pol = CostPolicy(COST)
    d = pol.decide(0.0, 100, {"floor": Action.STEP_UP})
    assert d.action is Action.STEP_UP and d.reasons[-1].rule == "rule_floor"
    # forced regardless of the score: still the rule's, even when the score alone would step up
    p_step = next(
        p for p in np.linspace(0, 1, 2001) if pol.best_action(p, 20_000) is Action.STEP_UP
    )
    d = pol.decide(p_step, 20_000, {"floor": Action.STEP_UP})
    assert d.action is Action.STEP_UP and d.reasons[-1].rule == "rule_floor"


def test_a_score_step_up_and_a_decline_floor_keep_their_labels():
    pol = CostPolicy(COST)
    p_step = next(
        p for p in np.linspace(0, 1, 2001) if pol.best_action(p, 20_000) is Action.STEP_UP
    )
    d = pol.decide(p_step, 20_000, {})
    assert d.action is Action.STEP_UP and d.reasons[-1].rule == "lowest_expected_cost"
    d = pol.decide(0.0, 100, {"floor": Action.DECLINE})
    assert d.action is Action.DECLINE and d.reasons[-1].rule == "floor"


def test_a_confirmations_split_into_rule_floor_and_score_and_sum_to_the_total():
    actions = ["step_up", "step_up", "approve", "step_up", "decline", "step_up"]
    floors = [Action.STEP_UP, None, None, None, Action.STEP_UP, Action.STEP_UP]
    benign = np.array([True, True, True, True, True, False])
    out = confirmation_split(actions, rule_floor_mask(floors), benign)
    assert out == {"rule_floor": 200.0, "score": 400.0, "total": 600.0}  # per 1,000 of 5 benign
    assert rule_floor_mask(floors).tolist() == [True, False, False, False, True, True]


def test_a_threshold_search_ignores_rule_floor_step_ups_when_asked():
    # two benign payments step up whatever the threshold (rule floor); one steps up on its score
    p = np.array([0.0, 0.0, 0.5, 0.9])
    low = [Action.STEP_UP, Action.STEP_UP, Action.APPROVE, Action.APPROVE]
    high = [Action.STEP_UP, Action.STEP_UP, Action.STEP_UP, Action.DECLINE]
    benign = np.array([True, True, True, False])
    sess = np.array(["a", "b", "c", "d"])
    floor = np.array([True, True, False, False])
    kw = {"resamples": 50, "seed": 1}
    # with the rule floor counted, 2 of 3 benign payments always confirm: never within 400/1,000
    assert first_within_budget(p, low, high, benign, sess, 400.0, **kw) is None
    t, rate = first_within_budget(p, low, high, benign, sess, 0.0, counted=~floor, **kw)
    assert rate == 0.0 and t > 0.5  # only the score step-up decides, and it must go
    t0, _ = first_within_budget(p, low, high, benign, sess, 400.0, counted=~floor, **kw)
    assert t0 == 0.0  # one score confirmation in 3 benign payments is within 400/1,000


@pytest.fixture(scope="module")
def small_split():
    spec = SplitSpec("x6b-unit", 400, 40, (1, 2, 3))
    return generate_split(spec, 42, seed=4343)


def test_a_calibration_with_the_rule_floor_separate_meets_the_score_budget(small_split):
    x3 = load_eval_config()
    layers = list(x3["configs"]["full"])
    doc = load_policy()
    cal = calibrate(small_split, doc, layers, 2.0, resamples=50, rule_floor_separate=True)
    plain = calibrate(small_split, doc, layers, 2.0, resamples=50)
    assert cal.threshold <= plain.threshold  # counting less can only allow a lower threshold
    if cal.budget_met:
        assert cal.confirmed_rate <= 2.0
    assert all("threshold" in t for t in cal.tried)


def test_a_offline_actions_carry_the_floor_for_the_mask():
    pol = CostPolicy(COST)
    inputs = [(0.0, 100, Action.STEP_UP), (0.0, 100, None)]
    _, low, _ = offline_actions(inputs, pol)
    assert [a.value for a in low] == ["step_up", "approve"]
    assert rule_floor_mask([f for _, _, f in inputs]).tolist() == [True, False]


# Fix B: calibrate at the stated deployment base rate ----------------------------------------------
def test_b_each_session_shares_weight_one_and_attacks_carry_the_base_rate():
    sess = np.array(["b1", "b1", "b1", "b2", "a1", "a1", "a2", "a2", "a2", "a2"])
    attack = np.array([False] * 4 + [True] * 6)
    w = base_rate_weights(sess, attack, 0.30)
    for s in np.unique(sess):  # equal within a session
        assert np.allclose(w[sess == s], w[sess == s][0])
    per = {s: w[sess == s].sum() for s in np.unique(sess)}
    assert per["b1"] == pytest.approx(per["b2"]) and per["a1"] == pytest.approx(per["a2"])
    assert w[attack].sum() / w.sum() == pytest.approx(0.30)
    assert w.sum() == pytest.approx(1.0)


def test_b_base_rate_weights_reject_a_split_without_both_kinds():
    with pytest.raises(ValueError):
        base_rate_weights(np.array(["a"]), np.array([True]), 0.3)
    with pytest.raises(ValueError):
        base_rate_weights(np.array(["a", "b"]), np.array([True, False]), 1.0)


def test_b_weighted_isotonic_is_monotone_and_keeps_the_weighted_fraud_rate():
    rng = np.random.default_rng(0)
    s = rng.random(400)
    y = (rng.random(400) < s).astype(float)
    w = rng.random(400) + 0.1
    cal = fit_weighted_isotonic(s, y, w)
    q = cal.transform(s)
    assert np.all(np.diff(cal.transform(np.linspace(0, 1, 101))) >= 0)
    assert float((w * q).sum() / w.sum()) == pytest.approx(float((w * y).sum() / w.sum()))


def test_b_downweighting_a_payment_heavy_attack_lowers_the_calibrated_probability():
    # 1 benign session of 1 payment and 1 attack session of 9 payments, all at the same score:
    # unweighted this reads as 90% fraud; at a 30% session base rate it is 30%.
    s = np.full(10, 0.5)
    y = np.array([0.0] + [1.0] * 9)
    sess = np.array(["b"] + ["a"] * 9)
    w = base_rate_weights(sess, sess == "a", 0.30)
    assert fit_weighted_isotonic(s, y, np.ones(10)).transform([0.5])[0] == pytest.approx(0.9)
    assert fit_weighted_isotonic(s, y, w).transform([0.5])[0] == pytest.approx(0.3)


# Fix C: monotone constraints on the XGBoost risk features -----------------------------------------
def test_c_constraint_signs_come_from_launch1_default_weights():
    signs = monotone_constraints()
    assert len(signs) == len(FEATURES) == 12
    assert signs == tuple(int(np.sign(DEFAULT_WEIGHTS[f])) for f in FEATURES)
    assert set(signs) == {1}


def test_c_a_monotone_model_never_lowers_risk_when_a_feature_rises():
    rng = np.random.default_rng(3)
    X = rng.random((600, 12))
    # a label that rises with feature 0 but falls with feature 1: unconstrained, the model learns
    # the fall; constrained, it may not
    y = ((X[:, 0] - X[:, 1] + 0.3 * rng.standard_normal(600)) > 0).astype(int)
    m = XGBoostBehaviorModel.fit_new(X, y, seed=0, monotone=True)
    free = XGBoostBehaviorModel.fit_new(X, y, seed=0)
    assert m.params["monotone_constraints"] == "(" + ",".join(["1"] * 12) + ")"
    assert "monotone_constraints" not in free.params
    base = rng.random((200, 12))
    for j in range(12):
        up = base.copy()
        up[:, j] = np.minimum(1.0, up[:, j] + 0.25)
        assert np.all(m.predict_proba(up)[:, 1] >= m.predict_proba(base)[:, 1] - 1e-9), j
    up = base.copy()
    up[:, 1] = np.minimum(1.0, up[:, 1] + 0.5)
    assert np.any(free.predict_proba(up)[:, 1] < free.predict_proba(base)[:, 1] - 1e-6)


def test_c_the_constraint_survives_save_and_load(tmp_path):
    rng = np.random.default_rng(5)
    X = rng.random((300, 12))
    y = (X[:, 0] > 0.5).astype(int)
    m = XGBoostBehaviorModel.fit_new(X, y, seed=0, monotone=True)
    loaded = XGBoostBehaviorModel.load(m.save(tmp_path / "m.json"))
    assert np.allclose(loaded.predict_proba(X), m.predict_proba(X))
    assert "monotone_constraints" in loaded.booster.save_config()
