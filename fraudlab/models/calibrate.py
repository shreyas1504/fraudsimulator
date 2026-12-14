"""M4 probability calibration: Platt scaling and isotonic regression, with Brier and ECE.

Calibrators are fitted on the validation split (pre-registration m4-decision). Which one the
policy uses is chosen *within* validation by cross-fitted Brier score, so the test split stays
untouched until the single final evaluation (isotonic always wins on its own fitting data).

Reliability error is the expected calibration error over equal-mass bins: rows sorted by
predicted probability, cut into ``bins`` groups of equal count, then
``sum_b (n_b / n) * |mean(p_b) - mean(y_b)|``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import minimize
from sklearn.isotonic import IsotonicRegression

CALIBRATORS = ("raw", "platt", "isotonic")
EPS = 1e-6


def brier(y: np.ndarray, p: np.ndarray) -> float:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    return float(np.mean((p - y) ** 2))


def _equal_mass_bins(p: np.ndarray, bins: int) -> list[np.ndarray]:
    order = np.argsort(np.asarray(p, float), kind="mergesort")
    return [b for b in np.array_split(order, bins) if len(b)]


def ece_equal_mass(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    n = len(y)
    return float(
        sum(len(b) / n * abs(p[b].mean() - y[b].mean()) for b in _equal_mass_bins(p, bins))
    )


def reliability_curve(y: np.ndarray, p: np.ndarray, bins: int = 10) -> list[dict[str, Any]]:
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    return [
        {"mean_pred": float(p[b].mean()), "frac_fraud": float(y[b].mean()), "n": len(b)}
        for b in _equal_mass_bins(p, bins)
    ]


def _logit(s: np.ndarray) -> np.ndarray:
    s = np.clip(np.asarray(s, float), EPS, 1 - EPS)
    return np.log(s / (1 - s))


class RawCalibrator:
    name = "raw"

    def fit(self, scores: np.ndarray, y: np.ndarray) -> RawCalibrator:
        return self

    def transform(self, scores: np.ndarray) -> np.ndarray:
        return np.clip(np.asarray(scores, float), 0.0, 1.0)


class PlattCalibrator:
    """p = sigmoid(a * logit(score) + b), fitted by maximum likelihood (no regularisation)."""

    name = "platt"

    def fit(self, scores: np.ndarray, y: np.ndarray) -> PlattCalibrator:
        z = _logit(scores)
        y = np.asarray(y, float)

        def nll(theta: np.ndarray) -> tuple[float, np.ndarray]:
            a, b = theta
            t = a * z + b
            # log(1 + exp(t)) - y * t, computed stably
            loss = np.logaddexp(0.0, t) - y * t
            g = 1.0 / (1.0 + np.exp(-t)) - y
            return float(loss.mean()), np.array([np.mean(g * z), np.mean(g)])

        res = minimize(nll, x0=np.array([1.0, 0.0]), jac=True, method="L-BFGS-B")
        self.a_, self.b_ = (float(v) for v in res.x)
        return self

    def transform(self, scores: np.ndarray) -> np.ndarray:
        t = self.a_ * _logit(scores) + self.b_
        return 1.0 / (1.0 + np.exp(-t))


class IsotonicCalibrator:
    name = "isotonic"

    def fit(self, scores: np.ndarray, y: np.ndarray) -> IsotonicCalibrator:
        self.model_ = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(
            np.asarray(scores, float), np.asarray(y, float)
        )
        return self

    def transform(self, scores: np.ndarray) -> np.ndarray:
        return np.asarray(self.model_.predict(np.asarray(scores, float)), float)


_KINDS = {"raw": RawCalibrator, "platt": PlattCalibrator, "isotonic": IsotonicCalibrator}


def make_calibrator(name: str) -> Any:
    if name not in _KINDS:
        raise KeyError(f"unknown calibrator {name!r}; known: {', '.join(CALIBRATORS)}")
    return _KINDS[name]()


def choose_calibrator(
    scores: np.ndarray, y: np.ndarray, folds: int = 5, seed: int = 0
) -> tuple[str, dict[str, float]]:
    """Platt or isotonic by out-of-fold Brier score inside the calibration (validation) data."""
    scores = np.asarray(scores, float)
    y = np.asarray(y, int)
    rng = np.random.default_rng(seed)
    fold = np.empty(len(y), int)
    for cls in (0, 1):  # stratified folds
        rows = np.flatnonzero(y == cls)
        fold[rows] = rng.permutation(len(rows)) % folds
    result: dict[str, float] = {}
    for name in ("platt", "isotonic"):
        pred = np.empty(len(y))
        for k in range(folds):
            test = fold == k
            cal = make_calibrator(name).fit(scores[~test], y[~test])
            pred[test] = cal.transform(scores[test])
        result[name] = brier(y, pred)
    best = min(result, key=lambda k: (result[k], k != "platt"))
    return best, result
