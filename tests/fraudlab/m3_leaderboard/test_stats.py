"""Acceptance 2: bootstrap CI on a known answer, Holm on a hand example, metric hand checks."""

from __future__ import annotations

import numpy as np
import pytest

from fraudlab.eval.leaderboard import (
    bootstrap_p_value,
    choose_cost_threshold,
    ci_coverage_check,
    decline_costs,
    holm,
    kendall_stability,
    load_config,
    recall_at_fpr,
)


def test_bootstrap_ci_covers_a_known_answer_in_at_least_93_of_100_trials():
    # Exactly the pre-registered check (configs/lab/m3_leaderboard.yaml, criterion 5): a
    # stratified design (fixed class counts) matching the stratified bootstrap; the population
    # PR-AUC is computed once on a large sample from the same distribution.
    cc = load_config()["coverage_check"]
    out = ci_coverage_check(
        trials=cc["trials"],
        n=cc["n"],
        prevalence=cc["prevalence"],
        shift=cc["shift"],
        n_resamples=cc["n_resamples"],
        population=cc["population"],
        seed=42,
    )
    assert out["trials"] == 100
    assert out["covered"] >= 93, out


def test_holm_matches_a_hand_computed_example():
    # p = [0.01, 0.04, 0.03, 0.005], m = 4
    # sorted: 0.005*4=0.02, 0.01*3=0.03, 0.03*2=0.06, 0.04*1=0.04 -> running max 0.02, 0.03, 0.06, 0.06
    adj = holm([0.01, 0.04, 0.03, 0.005])
    np.testing.assert_allclose(adj, [0.03, 0.06, 0.06, 0.02])


def test_holm_is_capped_at_one_and_keeps_order():
    adj = holm([0.5, 0.9, 0.2])
    np.testing.assert_allclose(adj, [1.0, 1.0, 0.6])
    assert holm([]).size == 0


def test_bootstrap_p_value_two_sided_with_plus_one_correction():
    assert bootstrap_p_value(np.full(999, 0.1)) == pytest.approx(2 / 1000)
    d = np.r_[np.full(500, 1.0), np.full(500, -1.0)]
    assert bootstrap_p_value(d) == 1.0
    d = np.r_[np.full(949, 1.0), np.full(50, -1.0)]
    assert bootstrap_p_value(d) == pytest.approx(2 * 51 / 1000)


def test_recall_at_one_percent_fpr_hand_example():
    # 200 legit scored 0..199, 4 frauds; 1% of 200 legit = 2 may be flagged: threshold is the
    # third-highest legit score (197); flagged = score > 197.
    legit = np.arange(200, dtype=float)
    fraud = np.array([250.0, 198.5, 197.0, 10.0])
    y = np.r_[np.zeros(200), np.ones(4)].astype(int)
    s = np.r_[legit, fraud]
    assert recall_at_fpr(y, s, 0.01) == pytest.approx(0.5)


def test_recall_at_fpr_with_ties_never_exceeds_the_budget():
    y = np.r_[np.zeros(100), np.ones(2)].astype(int)
    s = np.r_[np.full(100, 0.5), 0.9, 0.5]
    assert recall_at_fpr(y, s, 0.01) == pytest.approx(0.5)


def test_weighted_recall_equals_recall_on_repeated_rows():
    rng = np.random.default_rng(0)
    y = (rng.random(3000) < 0.05).astype(int)
    s = rng.normal(size=3000) + 2 * y
    w = rng.integers(0, 3, size=3000)
    rep = np.repeat(np.arange(3000), w)
    assert recall_at_fpr(y, s, 0.01, weights=w) == pytest.approx(
        recall_at_fpr(y[rep], s[rep], 0.01)
    )


def test_cost_threshold_hand_example():
    # decline cost 25; fraud losses are their amounts.
    y = np.array([1, 0, 1, 0, 0])
    s = np.array([0.9, 0.8, 0.7, 0.2, 0.1])
    amount = np.array([100.0, 50.0, 10.0, 30.0, 40.0])
    # decline top-1: 0 + 10 = 10; top-3: 25 + 0 = 25; none: 110 -> best is top-1 (t = 0.9)
    t = choose_cost_threshold(y, s, amount, decline_cost=25.0)
    assert t == pytest.approx(0.9)
    costs = decline_costs(y, s >= t, amount, decline_cost=25.0)
    np.testing.assert_allclose(costs, [0, 0, 10, 0, 0])
    assert choose_cost_threshold(np.array([0, 0]), np.array([0.1, 0.2]), np.ones(2), 25.0) == np.inf


def test_kendall_stability_is_one_for_a_stable_ranking_and_low_for_noise():
    full = np.array([0.9, 0.7, 0.5, 0.3, 0.1])
    stable = np.tile(full, (50, 1)) + 0.001 * np.random.default_rng(0).normal(size=(50, 5))
    out = kendall_stability(full, stable)
    assert out["mean"] == pytest.approx(1.0)
    assert out["p5"] == pytest.approx(1.0)
    noisy = np.random.default_rng(1).random((200, 5))
    assert kendall_stability(full, noisy)["mean"] < 0.3
