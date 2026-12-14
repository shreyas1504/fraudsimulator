"""Shared pieces of the M1 pipelines: the result record and threshold selection."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
from sklearn.metrics import precision_recall_curve

from fraudlab.data.ulb import FEATURES


@dataclass
class PipelineResult:
    """What one pipeline fit on, what it was scored on, and how it did there."""

    pr_auc: float
    threshold: float
    recall: float
    precision: float
    fit_row_ids: np.ndarray
    scaler_fit_row_ids: np.ndarray
    threshold_row_ids: np.ndarray
    eval_row_ids: np.ndarray
    y_threshold: np.ndarray = field(repr=False)
    scores_threshold: np.ndarray = field(repr=False)
    y_eval: np.ndarray = field(repr=False)
    scores_eval: np.ndarray = field(repr=False)
    model: Any = field(default=None, repr=False)
    feature_names: list[str] = field(default_factory=lambda: list(FEATURES))

    @property
    def n_eval(self) -> int:
        return len(self.eval_row_ids)


def best_f1_threshold(y: np.ndarray, scores: np.ndarray) -> float:
    """The score threshold with the highest F1 (first one on ties)."""
    precision, recall, thresholds = precision_recall_curve(np.asarray(y), np.asarray(scores))
    p, r = precision[:-1], recall[:-1]
    f1 = np.divide(2 * p * r, p + r, out=np.zeros_like(p), where=(p + r) > 0)
    return float(thresholds[int(np.argmax(f1))])


def rates_at(y: np.ndarray, scores: np.ndarray, threshold: float) -> tuple[float, float]:
    """(recall, precision) of the rule ``score >= threshold``."""
    y = np.asarray(y)
    pred = np.asarray(scores) >= threshold
    tp = float(np.sum(pred & (y == 1)))
    recall = tp / max(float(np.sum(y == 1)), 1.0)
    precision = tp / max(float(np.sum(pred)), 1.0)
    return recall, precision
