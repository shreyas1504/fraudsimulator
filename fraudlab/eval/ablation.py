"""Ablation: start from the leaky pipeline and apply one fix at a time, in the pre-registered
order. Each step's ``delta`` is the PR-AUC the fix removes (before minus after), so the deltas
telescope to the total inflation (leaky minus honest)."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from fraudlab.data.ulb import FEATURES
from fraudlab.eval._common import PipelineResult, best_f1_threshold, rates_at
from fraudlab.eval.honest import make_model, run_honest, time_split


@dataclass(frozen=True)
class PipelineSpec:
    label_copy: bool
    eval_rows: str  # "all" | "test"
    scaler_fit: str  # "all" | "train"
    threshold_on: str  # "test" | "validation"
    split: str  # "random" | "time"


@dataclass(frozen=True)
class Fix:
    name: str
    field: str
    value: Any

    def apply(self, spec: PipelineSpec) -> PipelineSpec:
        return dataclasses.replace(spec, **{self.field: self.value})


LEAKY_SPEC = PipelineSpec(True, "all", "all", "test", "random")
HONEST_SPEC = PipelineSpec(False, "test", "train", "validation", "time")
FIXES = (
    Fix("remove_label_copy", "label_copy", False),
    Fix("score_held_out_rows_only", "eval_rows", "test"),
    Fix("scaler_inside_pipeline", "scaler_fit", "train"),
    Fix("threshold_on_validation", "threshold_on", "validation"),
    Fix("time_ordered_split", "split", "time"),
)


@dataclass
class AblationResult:
    leaky: PipelineResult
    honest: PipelineResult
    steps: list[dict[str, Any]]

    @property
    def inflation(self) -> float:
        return self.leaky.pr_auc - self.honest.pr_auc


def _split(
    frame: pd.DataFrame,
    spec: PipelineSpec,
    seed: int,
    test_size: float,
    val_fraction_of_train: float,
    fractions: tuple[float, float, float] | list[float],
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray]:
    y = frame["Class"]
    if spec.split == "time":
        if spec.threshold_on == "validation":
            return time_split(frame, fractions)
        train, _, test = time_split(frame, (1 - test_size, 0.0, test_size))
        return train, None, test
    if spec.split != "random":
        raise ValueError(f"unknown split {spec.split!r}")
    train, test = train_test_split(
        frame.index.to_numpy(), test_size=test_size, random_state=seed, stratify=y
    )
    if spec.threshold_on == "validation":
        train, val = train_test_split(
            train, test_size=val_fraction_of_train, random_state=seed, stratify=y.loc[train]
        )
        return train, val, test
    return train, None, test


def run_spec(
    frame: pd.DataFrame,
    spec: PipelineSpec,
    seed: int = 42,
    test_size: float = 0.3,
    val_fraction_of_train: float = 0.25,
    fractions: tuple[float, float, float] | list[float] = (0.6, 0.2, 0.2),
    max_iter: int = 1000,
) -> PipelineResult:
    """Run one pipeline variant. The model is always fit as the spec says; with ``label_copy``
    the legacy code's copied label replaces its scores, exactly as the legacy default did."""
    train, val, test = _split(frame, spec, seed, test_size, val_fraction_of_train, fractions)
    X, y = frame[FEATURES], frame["Class"]
    all_ids = frame.index.to_numpy()

    if spec.scaler_fit == "all":
        scaler = StandardScaler().fit(X)
        lr = LogisticRegression(max_iter=max_iter, class_weight="balanced", random_state=seed)
        lr.fit(scaler.transform(X.loc[train]), y.loc[train])
        model: Any = (scaler, lr)

        def score(ids: np.ndarray) -> np.ndarray:
            return lr.predict_proba(scaler.transform(X.loc[ids]))[:, 1]

        scaler_ids = all_ids
    elif spec.scaler_fit == "train":
        model = make_model(seed, max_iter).fit(X.loc[train], y.loc[train])

        def score(ids: np.ndarray) -> np.ndarray:
            return model.predict_proba(X.loc[ids])[:, 1]

        scaler_ids = train.copy()
    else:
        raise ValueError(f"unknown scaler_fit {spec.scaler_fit!r}")

    if spec.label_copy:
        from fraudlab.eval.leaky import score_transactions

        copied, _ = score_transactions(frame.copy())
        copied_scores = copied["predicted_fraud"].astype(float)

        def score(ids: np.ndarray) -> np.ndarray:  # the bug replaces the model
            return copied_scores.loc[ids].to_numpy()

    thr_ids = test if spec.threshold_on == "test" else val
    eval_ids = all_ids if spec.eval_rows == "all" else test
    y_thr, s_thr = y.loc[thr_ids].to_numpy(), score(thr_ids)
    y_eval, s_eval = y.loc[eval_ids].to_numpy(), score(eval_ids)
    threshold = best_f1_threshold(y_thr, s_thr)
    recall, precision = rates_at(y_eval, s_eval, threshold)
    return PipelineResult(
        pr_auc=float(average_precision_score(y_eval, s_eval)),
        threshold=threshold,
        recall=recall,
        precision=precision,
        fit_row_ids=np.asarray(train),
        scaler_fit_row_ids=np.asarray(scaler_ids),
        threshold_row_ids=np.asarray(thr_ids),
        eval_row_ids=np.asarray(eval_ids),
        y_threshold=y_thr,
        scores_threshold=s_thr,
        y_eval=y_eval,
        scores_eval=s_eval,
        model=model,
    )


def run_ablation(
    frame: pd.DataFrame,
    seed: int = 42,
    test_size: float = 0.3,
    val_fraction_of_train: float = 0.25,
    fractions: tuple[float, float, float] | list[float] = (0.6, 0.2, 0.2),
    max_iter: int = 1000,
) -> AblationResult:
    kw = {
        "seed": seed,
        "test_size": test_size,
        "val_fraction_of_train": val_fraction_of_train,
        "fractions": fractions,
        "max_iter": max_iter,
    }
    spec = LEAKY_SPEC
    before = run_spec(frame, spec, **kw)
    leaky = before
    steps: list[dict[str, Any]] = []
    for i, fix in enumerate(FIXES, start=1):
        nxt = fix.apply(spec)
        after = run_spec(frame, nxt, **kw)
        steps.append(
            {
                "step": i,
                "fix": fix.name,
                "field": fix.field,
                "from": getattr(spec, fix.field),
                "to": fix.value,
                "pr_auc_before": before.pr_auc,
                "pr_auc_after": after.pr_auc,
                "delta": before.pr_auc - after.pr_auc,
                "recall_after": after.recall,
                "precision_after": after.precision,
                "threshold_after": after.threshold,
            }
        )
        spec, before = nxt, after
    honest = run_honest(frame, seed=seed, fractions=fractions, max_iter=max_iter)
    if spec != HONEST_SPEC or before.pr_auc != honest.pr_auc:
        raise RuntimeError(
            "ablation end state does not reproduce the standalone honest pipeline "
            f"({before.pr_auc!r} != {honest.pr_auc!r})"
        )
    return AblationResult(leaky=leaky, honest=honest, steps=steps)
