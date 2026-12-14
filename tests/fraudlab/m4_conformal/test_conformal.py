"""Split conformal false-alert control: threshold rule, coverage over 1,000 splits, drift failure.

Pre-registration: docs/preregistration/m4-conformal.md.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fraudlab.models.conformal import (
    class_conditional_threshold,
    conformal_threshold,
    false_alert_rate,
    logit_shift,
    naive_threshold,
    run_splits,
    summarize_rates,
)

ALPHAS = (0.01, 0.05, 0.10)


def _legit_scores(n: int, seed: int) -> np.ndarray:
    """Model-like probabilities: mostly near zero, long right tail."""
    rng = np.random.default_rng(seed)
    return 1.0 / (1.0 + np.exp(-rng.normal(-4.0, 1.5, n)))


def test_threshold_is_the_ceil_n_plus_1_order_statistic():
    cal = np.arange(1.0, 10.0)  # n = 9
    assert conformal_threshold(cal, 0.10) == 9.0  # ceil(10 * 0.9) = 9
    assert conformal_threshold(cal, 0.20) == 8.0  # ceil(10 * 0.8) = 8
    assert conformal_threshold(cal[::-1], 0.20) == 8.0  # order of input does not matter


def test_threshold_is_infinite_when_the_order_statistic_does_not_exist():
    cal = np.arange(1.0, 10.0)  # ceil(10 * 0.95) = 10 > n
    assert math.isinf(conformal_threshold(cal, 0.05))
    assert false_alert_rate(np.array([1e9]), conformal_threshold(cal, 0.05)) == 0.0


def test_naive_threshold_lacks_the_finite_sample_correction():
    cal = np.arange(1.0, 101.0)  # n = 100
    # naive: ceil(n * (1 - alpha)) = 95th value; conformal: ceil(101 * 0.95) = 96th value
    assert naive_threshold(cal, 0.05) == 95.0
    assert conformal_threshold(cal, 0.05) == 96.0


def test_class_conditional_threshold_ignores_fraud_rows():
    scores = np.array([0.1, 0.2, 0.3, 0.4, 0.99, 0.98])
    y = np.array([0, 0, 0, 0, 1, 1])
    assert class_conditional_threshold(scores, y, 0.2) == conformal_threshold(scores[y == 0], 0.2)


def test_alerts_are_strictly_above_the_threshold_so_ties_never_inflate_the_rate():
    cal = np.zeros(1000)  # every score tied
    t = conformal_threshold(cal, 0.05)
    assert false_alert_rate(np.zeros(500), t) == 0.0


@settings(max_examples=100, deadline=None)
@given(
    st.lists(st.floats(0, 1, allow_nan=False), min_size=5, max_size=200),
    st.floats(0.005, 0.5),
    st.floats(0.005, 0.5),
)
def test_threshold_is_monotone_in_alpha(cal, a1, a2):
    lo, hi = sorted((a1, a2))
    cal = np.array(cal)
    assert conformal_threshold(cal, hi) <= conformal_threshold(cal, lo)


@pytest.fixture(scope="module")
def splits():
    scores = _legit_scores(4000, seed=11)
    return run_splits(scores, ALPHAS, seeds=range(3000, 4000), deltas=(0.5, 1.0, 2.0))


@pytest.mark.parametrize("alpha", ALPHAS)
def test_mean_false_alert_rate_is_within_alpha_plus_two_standard_errors(splits, alpha):
    s = summarize_rates(splits["conformal"][alpha], alpha, splits["n_test"])
    assert s["n_splits"] == 1000
    assert s["mean"] <= alpha + 2 * s["se"]
    assert s["mean_within_alpha_plus_2se"] is True


@pytest.mark.parametrize("alpha", ALPHAS)
def test_ninety_percent_of_splits_are_within_three_binomial_sds(splits, alpha):
    s = summarize_rates(splits["conformal"][alpha], alpha, splits["n_test"])
    bound = alpha + 3 * math.sqrt(alpha * (1 - alpha) / splits["n_test"])
    assert s["binomial_bound"] == pytest.approx(bound)
    assert s["share_within_binomial_bound"] >= 0.90


def test_drift_visibly_breaks_the_guarantee(splits):
    """Recorded demonstration: a 2-sd logit shift of legitimate scores pushes alpha = 0.05 past 2x."""
    rates = splits["drift"][0.05]
    assert set(rates) == {0.5, 1.0, 2.0}
    means = {d: float(np.mean(r)) for d, r in rates.items()}
    assert means[0.5] < means[1.0] < means[2.0]
    assert means[2.0] >= 2 * 0.05


def test_logit_shift_moves_scores_up_by_delta_calibration_sds():
    cal = _legit_scores(2000, seed=3)
    test = _legit_scores(2000, seed=4)
    shifted = logit_shift(test, cal, delta=1.0)
    lg = np.log(cal / (1 - cal))
    d = np.log(shifted / (1 - shifted)) - np.log(test / (1 - test))
    assert np.allclose(d, np.std(lg))
    assert np.all((shifted > 0) & (shifted < 1))


def test_splits_are_deterministic_and_half_half():
    scores = _legit_scores(1001, seed=5)
    a = run_splits(scores, (0.05,), seeds=range(3000, 3020), deltas=(1.0,))
    b = run_splits(scores, (0.05,), seeds=range(3000, 3020), deltas=(1.0,))
    assert a["n_cal"] == 500 and a["n_test"] == 501
    assert np.array_equal(a["conformal"][0.05], b["conformal"][0.05])
    assert np.array_equal(a["drift"][0.05][1.0], b["drift"][0.05][1.0])
    assert set(a) >= {"conformal", "naive", "full_set", "drift"}
