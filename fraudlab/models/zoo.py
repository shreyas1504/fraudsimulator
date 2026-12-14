"""M3 model zoo: five detectors behind ``contracts.detector.Detector``, plus a prior-only floor.

Every model takes a float matrix and returns ``predict_proba`` of shape (n, 2). Each has a fixed,
pre-declared search space; ``sample_configs`` draws the same budget of configurations for every
model from its space with a seeded generator (pre-registration: 8 per model, chosen on
validation PR-AUC). Thread counts are fixed so a seeded run is bit-for-bit repeatable.

Isolation Forest is unsupervised: it ignores ``y`` when fitting. Its anomaly score is mapped to
[0, 1] by a logistic transform centred on the training median and scaled by the training IQR,
which is strictly monotone (no ties from clipping), so ranking metrics see the raw ordering.
"""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np
from lightgbm import LGBMClassifier
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from contracts import CONTRACT_VERSION

N_JOBS = 4

MODEL_NAMES = ("logreg", "random_forest", "xgboost", "lightgbm", "isolation_forest")

SEARCH_SPACES: dict[str, dict[str, list[Any]]] = {
    "logreg": {
        "C": [0.01, 0.1, 1.0, 10.0],
        "class_weight": [None, "balanced"],
    },
    "random_forest": {
        "n_estimators": [100, 200],
        "max_depth": [None, 8, 16],
        "min_samples_leaf": [1, 5, 20],
        "max_features": ["sqrt", 0.5],
        "class_weight": [None, "balanced_subsample"],
    },
    "xgboost": {
        "n_estimators": [200, 400],
        "max_depth": [3, 5, 7],
        "learning_rate": [0.05, 0.1],
        "subsample": [0.8, 1.0],
        "colsample_bytree": [0.8, 1.0],
        "min_child_weight": [1, 5],
        "scale_pos_weight": [1.0, 10.0],
    },
    "lightgbm": {
        "n_estimators": [200, 400],
        "num_leaves": [15, 31, 63],
        "learning_rate": [0.05, 0.1],
        "min_child_samples": [20, 50],
        "subsample": [0.8, 1.0],
        "colsample_bytree": [0.8, 1.0],
        "scale_pos_weight": [1.0, 10.0],
    },
    "isolation_forest": {
        "n_estimators": [100, 200],
        "max_samples": [256, 1024, "auto"],
        "max_features": [0.5, 1.0],
        "bootstrap": [False, True],
    },
}


def _grid(name: str) -> list[dict[str, Any]]:
    space = SEARCH_SPACES[name]
    keys = list(space)
    return [dict(zip(keys, combo, strict=True)) for combo in itertools.product(*space.values())]


def sample_configs(name: str, n: int, seed: int) -> list[dict[str, Any]]:
    """``n`` distinct configurations drawn without replacement from the model's grid."""
    grid = _grid(name)
    if n > len(grid):
        raise ValueError(f"{name}: budget {n} exceeds the {len(grid)} configurations in its space")
    picks = np.random.default_rng(seed).choice(len(grid), size=n, replace=False)
    return [dict(grid[int(i)]) for i in picks]


def _as_float(X: Any) -> np.ndarray:
    return np.asarray(X, dtype=float)


def _two_columns(p: np.ndarray) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 0.0, 1.0)
    return np.column_stack([1.0 - p, p])


class _Base:
    """Shared plumbing: name, contract version, params, seeded estimator."""

    name = "base"
    contract_version = CONTRACT_VERSION

    def __init__(self, params: dict[str, Any] | None = None, seed: int = 0) -> None:
        params = dict(params or {})
        unknown = set(params) - set(SEARCH_SPACES.get(self.name, {}))
        if unknown:
            raise KeyError(f"{self.name}: unknown parameters {sorted(unknown)}")
        self.params = params
        self.seed = int(seed)
        self.model: Any = None

    def _build(self) -> Any:  # pragma: no cover - every subclass overrides
        raise NotImplementedError

    def fit(self, X: Any, y: Any, sample_weight: Any = None) -> _Base:
        self.model = self._build()
        kw = {} if sample_weight is None else {self._weight_arg(): np.asarray(sample_weight)}
        self.model.fit(_as_float(X), np.asarray(y).astype(int), **kw)
        return self

    def _weight_arg(self) -> str:
        return "sample_weight"

    def predict_proba(self, X: Any) -> np.ndarray:
        return _two_columns(self.model.predict_proba(_as_float(X))[:, 1])

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.params}, seed={self.seed})"


class LogRegDetector(_Base):
    name = "logreg"

    def _build(self) -> Any:
        # The search space is stated in the familiar inverse strength C; scikit-learn >= 1.10
        # takes alpha = 1 / C (identical fit).
        params = dict(self.params)
        if "C" in params:
            params["alpha"] = 1.0 / params.pop("C")
        return Pipeline(
            [
                ("scale", StandardScaler()),
                ("lr", LogisticRegression(max_iter=2000, **params)),
            ]
        )

    def _weight_arg(self) -> str:
        return "lr__sample_weight"


class RandomForestDetector(_Base):
    name = "random_forest"

    def _build(self) -> Any:
        return RandomForestClassifier(random_state=self.seed, n_jobs=N_JOBS, **self.params)

    def predict_proba(self, X: Any) -> np.ndarray:
        # Averaging trees across threads adds in a varying order (last-bit differences);
        # one thread at prediction time keeps seeded runs bit-for-bit identical.
        self.model.set_params(n_jobs=1)
        try:
            return super().predict_proba(X)
        finally:
            self.model.set_params(n_jobs=N_JOBS)


class XGBoostDetector(_Base):
    name = "xgboost"

    def _build(self) -> Any:
        return XGBClassifier(
            tree_method="hist",
            random_state=self.seed,
            n_jobs=N_JOBS,
            eval_metric="aucpr",
            verbosity=0,
            **self.params,
        )


class LightGBMDetector(_Base):
    name = "lightgbm"

    def _build(self) -> Any:
        return LGBMClassifier(
            subsample_freq=1,
            random_state=self.seed,
            n_jobs=N_JOBS,
            deterministic=True,
            force_row_wise=True,
            verbose=-1,
            **self.params,
        )


class IsolationForestDetector(_Base):
    """Unsupervised: ``y`` is ignored; higher anomaly score means more likely fraud."""

    name = "isolation_forest"

    def _build(self) -> Any:
        return IsolationForest(random_state=self.seed, n_jobs=N_JOBS, **self.params)

    def fit(self, X: Any, y: Any, sample_weight: Any = None) -> IsolationForestDetector:
        X = _as_float(X)
        self.model = self._build()
        kw = {} if sample_weight is None else {"sample_weight": np.asarray(sample_weight)}
        self.model.fit(X, **kw)
        raw = -self.model.score_samples(X)
        q25, q50, q75 = np.percentile(raw, [25, 50, 75])
        self.center_ = float(q50)
        self.scale_ = float(q75 - q25) or 1.0
        return self

    def predict_proba(self, X: Any) -> np.ndarray:
        raw = -self.model.score_samples(_as_float(X))
        z = (raw - self.center_) / self.scale_
        return _two_columns(1.0 / (1.0 + np.exp(-z)))


class PriorScorer:
    """Constant scorer: the training fraud rate for every row (the PR-AUC floor)."""

    name = "prior"
    contract_version = CONTRACT_VERSION

    def fit(self, X: Any, y: Any, sample_weight: Any = None) -> PriorScorer:
        y = np.asarray(y, dtype=float)
        w = np.ones_like(y) if sample_weight is None else np.asarray(sample_weight, dtype=float)
        self.prior_ = float(np.sum(w * y) / np.sum(w))
        return self

    def predict_proba(self, X: Any) -> np.ndarray:
        return _two_columns(np.full(len(X), self.prior_))


DETECTORS: dict[str, type[_Base]] = {
    "logreg": LogRegDetector,
    "random_forest": RandomForestDetector,
    "xgboost": XGBoostDetector,
    "lightgbm": LightGBMDetector,
    "isolation_forest": IsolationForestDetector,
}


def make_detector(name: str, params: dict[str, Any] | None = None, seed: int = 0) -> _Base:
    if name not in DETECTORS:
        raise KeyError(f"unknown model {name!r}; known: {', '.join(MODEL_NAMES)}")
    return DETECTORS[name](params, seed=seed)
