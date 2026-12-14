"""Acceptance 5: the bootstrap CI helper passes synthetic known-answer tests."""

from __future__ import annotations

import numpy as np
import pytest
from sklearn.metrics import average_precision_score

from fraudlab.eval.bootstrap import (
    average_precision,
    bootstrap_ap,
    bootstrap_ap_diff,
    bootstrap_statistic,
    percentile_ci,
    stratified_resample,
)


def test_fast_average_precision_matches_sklearn_with_weights_and_ties():
    rng = np.random.default_rng(0)
    y = (rng.random(2000) < 0.05).astype(int)
    s = np.round(rng.random(2000) + y * 0.5, 2)  # rounding creates ties
    w = rng.integers(0, 4, size=2000).astype(float)
    assert average_precision(y, s) == pytest.approx(average_precision_score(y, s), abs=1e-12)
    assert average_precision(y, s, w) == pytest.approx(
        average_precision_score(y, s, sample_weight=w), abs=1e-12
    )


def test_percentile_ci_known_answer():
    lo, hi = percentile_ci(np.arange(1000, dtype=float), alpha=0.05)
    assert lo == pytest.approx(24.975)
    assert hi == pytest.approx(974.025)


def test_bootstrap_ci_of_a_mean_matches_the_normal_theory_answer():
    rng = np.random.default_rng(1)
    x = rng.normal(0.0, 1.0, 4000)
    r = bootstrap_statistic(x, np.mean, n_resamples=1000, seed=42)
    half = 1.96 * x.std(ddof=1) / np.sqrt(len(x))
    assert r.ci_low == pytest.approx(x.mean() - half, abs=0.01)
    assert r.ci_high == pytest.approx(x.mean() + half, abs=0.01)


def test_perfect_classifier_has_a_degenerate_ci_at_one():
    y = np.array([0] * 95 + [1] * 5)
    r = bootstrap_ap(y, y.astype(float), n_resamples=200, seed=42)
    assert r.point == 1.0 and r.ci_low == 1.0 and r.ci_high == 1.0


def test_stratified_resamples_keep_class_counts():
    y = np.array([0] * 990 + [1] * 10)
    rng = np.random.default_rng(3)
    for _ in range(50):
        idx = stratified_resample(y, rng)
        assert y[idx].sum() == 10 and len(idx) == 1000


def test_bootstrap_is_deterministic_for_a_seed_and_covers_the_point():
    rng = np.random.default_rng(4)
    y = (rng.random(3000) < 0.03).astype(int)
    s = rng.random(3000) + y * 0.8
    a = bootstrap_ap(y, s, n_resamples=300, seed=42)
    b = bootstrap_ap(y, s, n_resamples=300, seed=42)
    assert np.array_equal(a.samples, b.samples)
    assert a.ci_low <= a.point <= a.ci_high


def test_paired_and_independent_difference():
    rng = np.random.default_rng(5)
    y = (rng.random(3000) < 0.03).astype(int)
    s1 = rng.random(3000) + y * 1.0
    s2 = rng.random(3000) + y * 0.3
    paired = bootstrap_ap_diff(y, s1, y, s2, n_resamples=300, seed=42, paired=True)
    indep = bootstrap_ap_diff(y, s1, y, s2, n_resamples=300, seed=42, paired=False)
    point = average_precision_score(y, s1) - average_precision_score(y, s2)
    assert paired.point == pytest.approx(point) and indep.point == pytest.approx(point)
    assert paired.method == "paired" and indep.method == "independent"
    assert paired.ci_low > 0
    with pytest.raises(ValueError):
        bootstrap_ap_diff(y, s1, y[:10], s2[:10], n_resamples=10, seed=1, paired=True)
