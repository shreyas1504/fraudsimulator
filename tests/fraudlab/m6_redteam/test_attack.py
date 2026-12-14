"""The constrained attacker: constraints and budget always hold, evasion grows with the budget."""

from __future__ import annotations

import importlib.util
import itertools
from pathlib import Path

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from fraudlab.redteam.attack import attack, evasion_curve, threshold_at_fpr
from fraudlab.redteam.constraints import apply_params, check_params

_spec = importlib.util.spec_from_file_location("m6_toy", Path(__file__).with_name("_toy.py"))
toy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(toy)


@settings(max_examples=40, deadline=None)
@given(
    budget=st.integers(1, 60),
    seed=st.integers(0, 10_000),
    mode=st.sampled_from(["search", "random"]),
)
def test_attacker_never_violates_a_constraint_or_the_budget(layout, cons, budget, seed, mode):
    X = toy.make_rows(12, seed)
    t = float(np.quantile(toy.toy_score(X), 0.3))
    calls = []

    def score(rows):
        calls.append(len(rows))
        return toy.toy_score(rows)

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
    X = toy.make_rows(300, 7)
    s = toy.toy_score(X)
    t = float(np.quantile(s, 0.5))
    res = attack(toy.toy_score, X, t, layout, cons, budget=200, seed=1)
    curve = evasion_curve(res, [0, 5, 20, 50, 100, 200])
    rates = [curve[q] for q in (0, 5, 20, 50, 100, 200)]
    assert rates[0] == 0.0
    assert all(a <= b for a, b in itertools.pairwise(rates))
    assert rates[-1] > rates[1]


def test_already_undetected_rows_cost_nothing_and_do_not_count(layout, cons):
    X = toy.make_rows(50, 8)
    s = toy.toy_score(X)
    t = float(np.median(s))
    res = attack(toy.toy_score, X, t, layout, cons, budget=30, seed=2)
    missed = s <= t
    assert np.array_equal(res.detected0, ~missed)
    assert np.all(res.queries[missed] == 0)
    assert np.all(np.isinf(res.first_evasion[missed]))


def test_successful_evasions_score_below_the_threshold_on_every_part(layout, cons):
    X = toy.make_rows(200, 9)
    t = float(np.quantile(toy.toy_score(X), 0.6))
    res = attack(toy.toy_score, X, t, layout, cons, budget=100, seed=3)
    assert len(res.evasive_rows) > 0
    assert np.all(toy.toy_score(res.evasive_rows) <= t)
    ok = np.isfinite(res.first_evasion)
    assert np.all(res.first_evasion[ok] <= res.queries[ok])


def test_search_beats_random_when_evasion_needs_a_narrow_corner(layout, cons):
    """Local search exists for this case: evading needs a smaller amount, a time about 5 hours
    later and no split, with a smooth score leading there. (On a broad model where random draws
    already reach every reachable evasion, the two tie; that is not what search is for.)"""
    X = toy.make_rows(300, 5)
    X[:, 0] = np.log1p(100.0)
    X[:, 3], X[:, 4] = 0.0, 1.0
    X[:, 9] = X[:, 10] = 0.0
    target = 2 * np.pi * 5 / 24

    def needle(R):
        ang = np.arctan2(R[:, 3], R[:, 4])
        z = -1 + 15 * np.maximum(0, R[:, 0] - np.log1p(83)) + 3 * (1 - np.cos(ang - target))
        return 1 / (1 + np.exp(-(z + 3 * R[:, 9])))

    t = float(1 / (1 + np.exp(0.5)))
    assert np.all(needle(X) > t)
    s = evasion_curve(attack(needle, X, t, layout, cons, budget=60, seed=4), [60])[60]
    r = evasion_curve(attack(needle, X, t, layout, cons, budget=60, seed=4, mode="random"), [60])[
        60
    ]
    assert s > r + 0.2


def test_same_seed_same_attack(layout, cons):
    X = toy.make_rows(60, 11)
    t = float(np.quantile(toy.toy_score(X), 0.5))
    a = attack(toy.toy_score, X, t, layout, cons, budget=50, seed=5)
    b = attack(toy.toy_score, X, t, layout, cons, budget=50, seed=5)
    assert np.array_equal(a.first_evasion, b.first_evasion)
    assert np.array_equal(a.queries, b.queries)


def test_threshold_flags_at_most_the_budgeted_share_of_legitimate_rows():
    s = np.r_[np.arange(1000) / 1000.0, np.full(20, 0.5)]
    t = threshold_at_fpr(s, 0.01)
    assert np.mean(s > t) <= 0.01
    assert t == np.sort(s)[::-1][int(np.floor(0.01 * len(s)))]
