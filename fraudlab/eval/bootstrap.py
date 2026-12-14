"""Percentile bootstrap confidence intervals, with a fast weighted average precision.

``average_precision`` reproduces ``sklearn.metrics.average_precision_score`` (ties handled the
same way) but accepts integer resample counts as weights, so 1,000 resamples of 285k rows take
seconds: the rows are sorted once and each resample is a weighted cumulative sum.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class BootstrapResult:
    point: float
    ci_low: float
    ci_high: float
    n: int
    n_resamples: int
    alpha: float
    method: str = "percentile"
    samples: np.ndarray = field(default_factory=lambda: np.empty(0), repr=False)


def percentile_ci(samples: np.ndarray, alpha: float = 0.05) -> tuple[float, float]:
    lo, hi = np.percentile(
        np.asarray(samples, dtype=float), [100 * alpha / 2, 100 * (1 - alpha / 2)]
    )
    return float(lo), float(hi)


class _SortedScores:
    """Rows sorted by descending score, with the end index of every tie group."""

    def __init__(self, y: np.ndarray, scores: np.ndarray) -> None:
        y = np.asarray(y).astype(float)
        scores = np.asarray(scores, dtype=float)
        if y.shape != scores.shape:
            raise ValueError("y and scores must have the same shape")
        self.order = np.argsort(-scores, kind="mergesort")
        self.y = y[self.order]
        s = scores[self.order]
        self.ends = np.r_[np.flatnonzero(np.diff(s)), len(s) - 1]

    def ap(self, weights: np.ndarray | None = None) -> float:
        w = np.ones_like(self.y) if weights is None else np.asarray(weights, float)[self.order]
        tps = np.cumsum(self.y * w)[self.ends]
        fps = np.cumsum((1 - self.y) * w)[self.ends]
        if tps[-1] <= 0:
            return float("nan")
        ps = tps + fps
        precision = np.divide(tps, ps, out=np.zeros_like(tps), where=ps != 0)
        recall = tps / tps[-1]
        return float(np.sum(np.diff(np.r_[0.0, recall]) * precision))


def average_precision(
    y: np.ndarray, scores: np.ndarray, weights: np.ndarray | None = None
) -> float:
    """Average precision (PR-AUC), identical to sklearn's step-wise definition."""
    return _SortedScores(y, scores).ap(weights)


def stratified_resample(y: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Row indices of one resample drawn with replacement within each class."""
    y = np.asarray(y)
    parts = []
    for cls in np.unique(y):
        rows = np.flatnonzero(y == cls)
        parts.append(rng.choice(rows, size=len(rows), replace=True))
    return np.concatenate(parts)


def _resample(y: np.ndarray, rng: np.random.Generator, stratified: bool) -> np.ndarray:
    if stratified:
        return stratified_resample(y, rng)
    return rng.integers(0, len(y), size=len(y))


def bootstrap_ap(
    y: np.ndarray,
    scores: np.ndarray,
    n_resamples: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
    stratified: bool = True,
) -> BootstrapResult:
    """Percentile CI of the average precision, resampling rows (within class by default)."""
    y = np.asarray(y)
    ss = _SortedScores(y, scores)
    rng = np.random.default_rng(seed)
    samples = np.empty(n_resamples)
    for b in range(n_resamples):
        w = np.bincount(_resample(y, rng, stratified), minlength=len(y))
        samples[b] = ss.ap(w)
    lo, hi = percentile_ci(samples, alpha)
    return BootstrapResult(ss.ap(), lo, hi, len(y), n_resamples, alpha, "percentile", samples)


def bootstrap_ap_diff(
    y_a: np.ndarray,
    s_a: np.ndarray,
    y_b: np.ndarray,
    s_b: np.ndarray,
    n_resamples: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
    paired: bool = False,
    stratified: bool = True,
) -> BootstrapResult:
    """CI of AP(a) - AP(b).

    ``paired=True`` resamples the same row indices for both (the row sets must coincide);
    otherwise each side is resampled independently from its own child seed and the
    differences of the two resample series are taken.
    """
    y_a, y_b = np.asarray(y_a), np.asarray(y_b)
    a, b = _SortedScores(y_a, s_a), _SortedScores(y_b, s_b)
    samples = np.empty(n_resamples)
    if paired:
        if len(y_a) != len(y_b) or not np.array_equal(y_a, y_b):
            raise ValueError("a paired bootstrap needs the same rows (and labels) on both sides")
        rng = np.random.default_rng(seed)
        for i in range(n_resamples):
            w = np.bincount(_resample(y_a, rng, stratified), minlength=len(y_a))
            samples[i] = a.ap(w) - b.ap(w)
    else:
        rng_a, rng_b = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(2))
        for i in range(n_resamples):
            wa = np.bincount(_resample(y_a, rng_a, stratified), minlength=len(y_a))
            wb = np.bincount(_resample(y_b, rng_b, stratified), minlength=len(y_b))
            samples[i] = a.ap(wa) - b.ap(wb)
    lo, hi = percentile_ci(samples, alpha)
    method = "paired" if paired else "independent"
    return BootstrapResult(
        a.ap() - b.ap(), lo, hi, len(y_a) + len(y_b), n_resamples, alpha, method, samples
    )


def bootstrap_statistic(
    values: np.ndarray,
    stat: Callable[[np.ndarray], float],
    n_resamples: int = 1000,
    seed: int = 42,
    alpha: float = 0.05,
) -> BootstrapResult:
    """Generic iid percentile bootstrap of ``stat(values)``."""
    values = np.asarray(values)
    rng = np.random.default_rng(seed)
    samples = np.array(
        [stat(values[rng.integers(0, len(values), size=len(values))]) for _ in range(n_resamples)]
    )
    lo, hi = percentile_ci(samples, alpha)
    return BootstrapResult(
        float(stat(values)), lo, hi, len(values), n_resamples, alpha, "percentile", samples
    )
