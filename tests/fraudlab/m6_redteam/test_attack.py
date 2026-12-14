"""The constrained attacker: constraints and budget always hold, evasion grows with the budget."""

from __future__ import annotations

import itertools

import numpy as np
from conftest import make_rows, toy_score
from hypothesis import given, settings
from hypothesis import strategies as st

from fraudlab.redteam.attack import attack, evasion_curve, threshold_at_fpr
from fraudlab.redteam.constraints import apply_params, check_params


@settings(max_examples=40, deadline=None)
@given(
    budget=st.integers(1, 60),
    seed=st.integers(0, 10_000),
    mode=st.sampled_from(["search", "random"]),
)
def test_attacker_never_violates_a_constraint_or_the_budget(layout, cons, budget, seed, mode):
    X = make_rows(12, seed)
    t = float(np.quantile(toy_score(X), 0.3))
    calls = []

    def score(rows):
        calls.append(len(rows))
        return toy_score(rows)

    res = attack(score, X, t, layout, cons, budget=budget, seed=seed, mode=mode, trace=True)
    used = np.zeros(len(X))
    for i, f, h, mcc, k, rows in res.trace:
        orig = layout.category_of(X[i])
        assert check_params(cons, orig, f, h, mcc, k)
        assert np.allclose(rows, apply_params(layout, X[i], f, h, mcc, k))
        used[i] += k
    assert np.all(used <= budget)
    assert np.array_equal(used, res.queries)
    # the model is only ever asked about candidates, plus one baseline call for the originals
    assert sum(calls) == len(X) + used.sum()


def test_evasion_is_non_decreasing_in_the_budget(layout, cons):
    X = make_rows(300, 7)
    s = toy_score(X)
    t = float(np.quantile(s, 0.5))
    res = attack(toy_score, X, t, layout, cons, budget=200, seed=1)
    curve = evasion_curve(res, [0, 5, 20, 50, 100, 200])
    rates = [curve[q] for q in (0, 5, 20, 50, 100, 200)]
    assert rates[0] == 0.0
    assert all(a <= b for a, b in itertools.pairwise(rates))
    assert rates[-1] > rates[1]


def test_already_undetected_rows_cost_nothing_and_do_not_count(layout, cons):
    X = make_rows(50, 8)
    s = toy_score(X)
    t = float(np.median(s))
    res = attack(toy_score, X, t, layout, cons, budget=30, seed=2)
    missed = s <= t
    assert np.array_equal(res.detected0, ~missed)
    assert np.all(res.queries[missed] == 0)
    assert np.all(np.isinf(res.first_evasion[missed]))


def test_successful_evasions_score_below_the_threshold_on_every_part(layout, cons):
    X = make_rows(200, 9)
    t = float(np.quantile(toy_score(X), 0.6))
    res = attack(toy_score, X, t, layout, cons, budget=100, seed=3)
    assert len(res.evasive_rows) > 0
    assert np.all(toy_score(res.evasive_rows) <= t)
    ok = np.isfinite(res.first_evasion)
    assert np.all(res.first_evasion[ok] <= res.queries[ok])


def test_search_beats_random_on_a_smooth_model(layout, cons):
    X = make_rows(400, 10)
    t = float(np.quantile(toy_score(X), 0.7))
    s = evasion_curve(attack(toy_score, X, t, layout, cons, budget=40, seed=4), [40])[40]
    r = evasion_curve(
        attack(toy_score, X, t, layout, cons, budget=40, seed=4, mode="random"), [40]
    )[40]
    assert s >= r


def test_same_seed_same_attack(layout, cons):
    X = make_rows(60, 11)
    t = float(np.quantile(toy_score(X), 0.5))
    a = attack(toy_score, X, t, layout, cons, budget=50, seed=5)
    b = attack(toy_score, X, t, layout, cons, budget=50, seed=5)
    assert np.array_equal(a.first_evasion, b.first_evasion)
    assert np.array_equal(a.queries, b.queries)


def test_threshold_flags_at_most_the_budgeted_share_of_legitimate_rows():
    s = np.r_[np.arange(1000) / 1000.0, np.full(20, 0.5)]
    t = threshold_at_fpr(s, 0.01)
    assert np.mean(s > t) <= 0.01
    assert t == np.sort(s)[::-1][int(np.floor(0.01 * len(s)))]
