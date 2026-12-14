"""Acceptance 2: calibration brings reliability error under the pre-registered 0.02."""

from __future__ import annotations

import numpy as np
import pytest

from fraudlab.models.calibrate import (
    CALIBRATORS,
    brier,
    choose_calibrator,
    ece_equal_mass,
    make_calibrator,
    reliability_curve,
)


def _miscalibrated(n: int, seed: int):
    rng = np.random.default_rng(seed)
    true_p = rng.beta(0.3, 8.0, n)  # skewed toward 0, like fraud
    y = (rng.random(n) < true_p).astype(int)
    score = true_p**0.4  # monotone but badly over-confident
    return score, y, true_p


def test_ece_hand_example():
    p = np.array([0.1, 0.1, 0.9, 0.9])
    y = np.array([0, 0, 1, 0])
    # 2 equal-mass bins: |0.1 - 0| * 0.5 + |0.9 - 0.5| * 0.5 = 0.25
    assert ece_equal_mass(y, p, bins=2) == pytest.approx(0.25)
    assert brier(y, p) == pytest.approx((0.01 + 0.01 + 0.01 + 0.81) / 4)


@pytest.mark.parametrize("name", ["platt", "isotonic"])
def test_calibrators_bring_reliability_error_under_the_preregistered_bound(name):
    s_fit, y_fit, _ = _miscalibrated(60_000, 1)
    s_test, y_test, _ = _miscalibrated(60_000, 2)
    raw = ece_equal_mass(y_test, s_test)
    cal = make_calibrator(name).fit(s_fit, y_fit)
    p = cal.transform(s_test)
    assert raw > 0.05
    assert ece_equal_mass(y_test, p) <= 0.02
    assert brier(y_test, p) < brier(y_test, s_test)
    assert ((p >= 0) & (p <= 1)).all()


def test_calibrators_are_monotone_and_raw_is_identity():
    s, y, _ = _miscalibrated(20_000, 3)
    grid = np.linspace(0, 1, 101)
    for name in CALIBRATORS:
        out = make_calibrator(name).fit(s, y).transform(grid)
        assert np.all(np.diff(out) >= -1e-12), name
    np.testing.assert_array_equal(make_calibrator("raw").fit(s, y).transform(grid), grid)
    with pytest.raises(KeyError):
        make_calibrator("beta")


def test_choose_calibrator_uses_cross_fitted_brier_within_validation():
    s, y, _ = _miscalibrated(30_000, 4)
    name, scores = choose_calibrator(s, y, folds=5, seed=0)
    assert name in ("platt", "isotonic")
    assert set(scores) == {"platt", "isotonic"}
    assert scores[name] == min(scores.values())
    assert name == choose_calibrator(s, y, folds=5, seed=0)[0]


def test_reliability_curve_has_equal_mass_bins():
    s, y, _ = _miscalibrated(10_000, 5)
    curve = reliability_curve(y, s, bins=10)
    assert len(curve) == 10
    assert sum(b["n"] for b in curve) == 10_000
    assert all(abs(b["n"] - 1000) <= 1 for b in curve)
    assert all(0 <= b["mean_pred"] <= 1 and 0 <= b["frac_fraud"] <= 1 for b in curve)
