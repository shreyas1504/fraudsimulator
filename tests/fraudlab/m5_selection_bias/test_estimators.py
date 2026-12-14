"""Acceptance 1 and 2 on synthetic data with known propensities: IPW unbiased, naive not, variance reported."""

from __future__ import annotations

import numpy as np
import pytest

from fraudlab.bias.ipw import (
    ESTIMATORS,
    Observed,
    bootstrap_cis,
    estimate,
    summarize,
    truth,
)


def _population(rng: np.random.Generator, n: int = 100_000, rate: float = 0.02):
    y = (rng.random(n) < rate).astype(int)
    score = 1.2 * y + rng.normal(size=n)
    return y, score


def _observe(y, score, rng, flag_rate=0.01, explore=0.05, q=0.3) -> Observed:
    n = len(y)
    k = int(np.ceil(flag_rate * n))
    flagged = np.zeros(n, bool)
    flagged[np.argsort(-score, kind="mergesort")[:k]] = True
    explored = ~flagged & (rng.random(n) < explore)
    reviewed = flagged | explored
    propensity = np.where(flagged, 1.0, explore)
    chargeback = ~reviewed & (y == 1) & (rng.random(n) < q)
    label = np.where(reviewed, y, -1)
    return Observed(flagged, explored, propensity, label, chargeback)


def test_estimator_names_are_the_preregistered_ones():
    assert ESTIMATORS == ("naive", "naive_chargebacks", "ipw", "ipw_clipped", "ipw_self_normalized")


def test_ipw_ci_covers_the_truth_and_naive_ci_does_not():
    rng = np.random.default_rng(0)
    y, score = _population(rng)
    obs = _observe(y, score, rng)
    t = truth(y, obs.flagged)
    point = estimate(obs)
    cis = bootstrap_cis(obs, n_resamples=300, rng=np.random.default_rng(1))
    lo, hi = cis["fraud_rate"]["ipw"]
    assert lo <= t["fraud_rate"] <= hi
    lo, hi = cis["fraud_rate"]["naive"]
    assert hi < t["fraud_rate"]
    assert point["fraud_rate"]["naive"] < point["fraud_rate"]["naive_chargebacks"] < t["fraud_rate"]
    # recall: naive over-states it (missed frauds are invisible), IPW covers the truth
    lo, hi = cis["recall"]["ipw"]
    assert lo <= t["recall"] <= hi
    assert point["recall"]["naive_chargebacks"] > t["recall"]


def test_ipw_is_unbiased_over_repetitions_and_naive_is_not():
    rng = np.random.default_rng(5)
    y, score = _population(rng, n=40_000)
    t = truth(y, np.zeros(len(y), bool))["fraud_rate"]
    est = {e: [] for e in ESTIMATORS}
    for _ in range(300):
        obs = _observe(y, score, rng)
        for e, v in estimate(obs)["fraud_rate"].items():
            est[e].append((v - t) / t)
    assert abs(np.mean(est["ipw"])) < 0.02
    assert abs(np.mean(est["ipw_self_normalized"])) < 0.03
    assert np.mean(est["naive"]) < -0.20
    assert np.var(est["ipw"]) > np.var(est["naive"])  # the price of unbiasedness


def test_estimates_never_use_labels_of_unreviewed_events():
    rng = np.random.default_rng(2)
    y, score = _population(rng, n=20_000)
    obs = _observe(y, score, rng)
    with pytest.raises(ValueError, match="unreviewed"):
        Observed(obs.flagged, obs.explored, obs.propensity, np.where(True, y, -1), obs.chargeback)
    with pytest.raises(ValueError, match="propensit"):
        Observed(obs.flagged, obs.explored, np.zeros(len(y)), obs.label, obs.chargeback)
    with pytest.raises(ValueError, match="chargeback"):
        Observed(obs.flagged, obs.explored, obs.propensity, obs.label, obs.flagged.copy())


def test_bootstrap_with_compact_multinomial_matches_plain_resampling_in_distribution():
    rng = np.random.default_rng(3)
    y, score = _population(rng, n=20_000, rate=0.03)
    obs = _observe(y, score, rng, explore=0.1)
    cis = bootstrap_cis(obs, n_resamples=400, rng=np.random.default_rng(4))
    plain = []
    r2 = np.random.default_rng(6)
    for _ in range(400):
        idx = r2.integers(0, len(y), len(y))
        plain.append(estimate(obs.take(idx))["fraud_rate"]["ipw"])
    lo, hi = np.percentile(plain, [2.5, 97.5])
    assert cis["fraud_rate"]["ipw"][0] == pytest.approx(lo, rel=0.08)
    assert cis["fraud_rate"]["ipw"][1] == pytest.approx(hi, rel=0.08)


def test_clipping_caps_weights_at_the_percentile():
    flagged = np.array([True, False, False, False, False])
    explored = np.array([False, True, True, False, False])
    prop = np.array([1.0, 0.01, 0.5, 0.01, 0.01])
    label = np.array([1, 1, 0, -1, -1])
    obs = Observed(flagged, explored, prop, label, np.zeros(5, bool))
    est = estimate(obs, clip_percentile=50)
    # reviewed weights 1, 100, 2 -> cap at median 2: ipw_clipped = (1 + 2) / 5
    assert est["fraud_rate"]["ipw_clipped"] == pytest.approx(3 / 5)
    assert est["fraud_rate"]["ipw"] == pytest.approx(101 / 5)
    assert est["fraud_rate"]["ipw_self_normalized"] == pytest.approx(101 / 103 * 1)


def test_summary_reports_bias_coverage_and_variance_ratio_with_ci():
    rng = np.random.default_rng(9)
    reps = []
    for _ in range(40):
        t = 0.02
        reps.append(
            {
                "truth": {"fraud_rate": t, "recall": 0.5},
                "estimate": {
                    "fraud_rate": {
                        e: t * (0.7 if e.startswith("naive") else 1 + 0.2 * rng.normal())
                        for e in ESTIMATORS
                    },
                    "recall": dict.fromkeys(ESTIMATORS, 0.5),
                },
                "ci": {
                    "fraud_rate": dict.fromkeys(ESTIMATORS, (0.0, 1.0)),
                    "recall": dict.fromkeys(ESTIMATORS, (0.0, 0.4)),
                },
            }
        )
    s = summarize(reps, n_resamples=200, rng=np.random.default_rng(1))
    fr = s["fraud_rate"]
    assert fr["naive"]["rel_bias"]["value"] == pytest.approx(-0.3)
    assert fr["ipw"]["coverage"]["value"] == 1.0
    assert s["recall"]["ipw"]["coverage"]["value"] == 0.0
    vr = fr["ipw"]["variance_ratio"]
    assert vr["value"] is None  # naive variance is zero here: ratio undefined, not infinite
    assert {"value", "ci_low", "ci_high"} <= set(fr["ipw"]["rel_bias"])
