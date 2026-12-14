"""The honest pipeline: time-ordered split, scaling inside a Pipeline, threshold on validation.

- split on ``Time``: first 60% train, next 20% validation, last 20% test, no shuffling;
- ``StandardScaler`` + ``LogisticRegression(class_weight="balanced")`` in one sklearn Pipeline,
  fit on the training rows only (the same model family as the legacy code);
- the decision threshold is the best-F1 threshold on validation;
- PR-AUC, recall and precision are measured on the test rows only.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from fraudlab.data.ulb import FEATURES
from fraudlab.eval._common import PipelineResult, best_f1_threshold, rates_at

__all__ = ["PipelineResult", "best_f1_threshold", "make_model", "run_honest", "time_split"]


def time_split(
    frame: pd.DataFrame, fractions: tuple[float, float, float] | list[float] = (0.6, 0.2, 0.2)
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Row ids (index labels) of the train, validation and test splits, ordered by ``Time``."""
    if abs(sum(fractions) - 1.0) > 1e-9:
        raise ValueError("split fractions must sum to 1")
    order = np.argsort(frame["Time"].to_numpy(), kind="mergesort")
    ids = frame.index.to_numpy()[order]
    n = len(ids)
    a = round(fractions[0] * n)
    b = round((fractions[0] + fractions[1]) * n)
    return ids[:a], ids[a:b], ids[b:]


def make_model(seed: int, max_iter: int = 1000) -> Pipeline:
    return Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "model",
                LogisticRegression(max_iter=max_iter, class_weight="balanced", random_state=seed),
            ),
        ]
    )


def run_honest(
    frame: pd.DataFrame,
    seed: int = 42,
    fractions: tuple[float, float, float] | list[float] = (0.6, 0.2, 0.2),
    max_iter: int = 1000,
) -> PipelineResult:
    train, val, test = time_split(frame, fractions)
    X, y = frame[FEATURES], frame["Class"]
    model = make_model(seed, max_iter).fit(X.loc[train], y.loc[train])
    y_val, s_val = y.loc[val].to_numpy(), model.predict_proba(X.loc[val])[:, 1]
    threshold = best_f1_threshold(y_val, s_val)
    y_test, s_test = y.loc[test].to_numpy(), model.predict_proba(X.loc[test])[:, 1]
    recall, precision = rates_at(y_test, s_test, threshold)
    return PipelineResult(
        pr_auc=float(average_precision_score(y_test, s_test)),
        threshold=threshold,
        recall=recall,
        precision=precision,
        fit_row_ids=train,
        scaler_fit_row_ids=train.copy(),
        threshold_row_ids=val,
        eval_row_ids=test,
        y_threshold=y_val,
        scores_threshold=s_val,
        y_eval=y_test,
        scores_eval=s_test,
        model=model,
    )
