"""Class-conditional split conformal false-alert control.

Pre-registration: docs/preregistration/m4-conformal.md.

Only legitimate calibration scores set the threshold (class-conditional). With ``n`` calibration
scores the threshold is the ``ceil((n + 1)(1 - alpha))``-th smallest; an alert is raised when a
score is strictly above it. If calibration and test scores are exchangeable, the probability that
a legitimate test row alerts is at most ``alpha`` (ties only make it smaller). When the order
statistic does not exist (``n`` too small for ``alpha``) the threshold is ``+inf``: no alerts.

The guarantee is marginal and needs exchangeability; ``logit_shift`` builds the drift
demonstration that breaks it.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import Any

import numpy as np

_EPS = 1e-12


def _k(n: int, alpha: float, correction: bool) -> int:
    """1-based rank of the threshold; the tiny epsilon keeps exact products from rounding up."""
    return math.ceil(((n + 1) if correction else n) * (1.0 - alpha) - 1e-9)


def _order_statistic(sorted_scores: np.ndarray, k: int) -> float:
    """The k-th smallest (1-based) of an ascending array, or +inf if k > n."""
    if k > len(sorted_scores):
        return math.inf
    return float(sorted_scores[max(k, 1) - 1])


def conformal_threshold(cal_scores: np.ndarray, alpha: float) -> float:
    """Split conformal threshold: the ceil((n + 1)(1 - alpha))-th order statistic."""
    s = np.sort(np.asarray(cal_scores, dtype=float))
    return _order_statistic(s, _k(len(s), alpha, True))


def naive_threshold(cal_scores: np.ndarray, alpha: float) -> float:
    """Baseline without the finite-sample (n + 1) correction: the ceil(n(1 - alpha))-th value."""
    s = np.sort(np.asarray(cal_scores, dtype=float))
    return _order_statistic(s, _k(len(s), alpha, False))


def class_conditional_threshold(scores: np.ndarray, y: np.ndarray, alpha: float) -> float:
    """Conformal threshold from the legitimate (y == 0) rows only; fraud rows are ignored."""
    scores, y = np.asarray(scores, dtype=float), np.asarray(y)
    return conformal_threshold(scores[y == 0], alpha)


def false_alert_rate(test_scores: np.ndarray, threshold: float) -> float:
    """Share of (legitimate) test scores strictly above the threshold."""
    t = np.asarray(test_scores, dtype=float)
    return float(np.mean(t > threshold)) if len(t) else 0.0


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), _EPS, 1.0 - _EPS)
    return np.log(p) - np.log1p(-p)


def logit_shift(test_scores: np.ndarray, cal_scores: np.ndarray, delta: float) -> np.ndarray:
    """Drift: move test scores up by ``delta`` calibration standard deviations on the logit scale."""
    sd = float(np.std(_logit(cal_scores)))
    z = _logit(test_scores) + delta * sd
    return 1.0 / (1.0 + np.exp(-z))


def _rate_sorted(sorted_test: np.ndarray, t: float) -> float:
    n = len(sorted_test)
    return float(n - np.searchsorted(sorted_test, t, side="right")) / n


def run_splits(
    legit_scores: np.ndarray,
    alphas: Sequence[float],
    seeds: Iterable[int],
    deltas: Sequence[float] = (),
) -> dict[str, Any]:
    """Random 50/50 calibration/test splits of legitimate scores, one split per seed.

    Returns per-split false-alert rates for the conformal threshold, the naive quantile and a
    fixed threshold from the full legitimate set (no split), plus the conformal rate on drifted
    test scores for each ``delta``.
    """
    scores = np.asarray(legit_scores, dtype=float)
    n = len(scores)
    n_cal = n // 2
    n_test = n - n_cal
    full_sorted = np.sort(scores)
    full_t = {a: _order_statistic(full_sorted, _k(n, a, False)) for a in alphas}
    conf: dict[float, list[float]] = {a: [] for a in alphas}
    naive: dict[float, list[float]] = {a: [] for a in alphas}
    full: dict[float, list[float]] = {a: [] for a in alphas}
    drift: dict[float, dict[float, list[float]]] = {a: {d: [] for d in deltas} for a in alphas}
    seeds = list(seeds)
    for sd in seeds:
        perm = np.random.default_rng(sd).permutation(n)
        cal = np.sort(scores[perm[:n_cal]])
        test_raw = scores[perm[n_cal:]]
        test = np.sort(test_raw)
        shifted = {d: np.sort(logit_shift(test_raw, cal, d)) for d in deltas}
        for a in alphas:
            t = _order_statistic(cal, _k(n_cal, a, True))
            conf[a].append(_rate_sorted(test, t))
            naive[a].append(_rate_sorted(test, _order_statistic(cal, _k(n_cal, a, False))))
            full[a].append(_rate_sorted(test, full_t[a]))
            for d in deltas:
                drift[a][d].append(_rate_sorted(shifted[d], t))
    return {
        "n": n,
        "n_cal": n_cal,
        "n_test": n_test,
        "n_splits": len(seeds),
        "conformal": {a: np.array(v) for a, v in conf.items()},
        "naive": {a: np.array(v) for a, v in naive.items()},
        "full_set": {a: np.array(v) for a, v in full.items()},
        "drift": {a: {d: np.array(v) for d, v in dd.items()} for a, dd in drift.items()},
    }


def summarize_rates(rates: np.ndarray, alpha: float, n_test: int) -> dict[str, Any]:
    """Pre-registered summaries: mean, standard error across splits, 95th percentile, and the
    share of splits within alpha + 3 binomial standard deviations of the test size."""
    r = np.asarray(rates, dtype=float)
    b = len(r)
    se = float(np.std(r, ddof=1) / math.sqrt(b)) if b > 1 else 0.0
    bound = alpha + 3.0 * math.sqrt(alpha * (1.0 - alpha) / n_test)
    mean = float(np.mean(r))
    return {
        "mean": mean,
        "se": se,
        "p95": float(np.percentile(r, 95)),
        "n_splits": b,
        "binomial_bound": bound,
        "share_within_binomial_bound": float(np.mean(r <= bound)),
        "mean_within_alpha_plus_2se": bool(mean <= alpha + 2.0 * se),
    }
