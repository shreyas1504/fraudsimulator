"""Fit the serving model on the simulator's card stream with a time split.

Training features come from the offline DuckDB definitions, which M2 proved equal to the online
Redis store the service reads (``fraudlab/features/parity.py``), so training and serving see the
same numbers. No class weights: the expected-cost policy needs probabilities near the base rate.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from api.model import FEATURES, ServingModel, feature_row
from contracts.canonical import canonical_json, sha256_hex

TRAIN_SHARE = 0.7


def card_stream(seed: int) -> list[dict[str, Any]]:
    from fraudlab.data.simulator import load_config, simulate

    events = [e for e in simulate(load_config(), seed).events if e.get("card_id")]
    return sorted(events, key=lambda e: (e["event_ts"], e["event_id"]))


def split_ts(events: list[dict[str, Any]]) -> float:
    return float(np.quantile([e["event_ts"] for e in events], TRAIN_SHARE))


def design(events: list[dict[str, Any]]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    from fraudlab.features.offline_duckdb import offline_features

    online = offline_features(events)
    kept = [e for e in events if online[e["event_id"]] is not None]
    x = np.array([[feature_row(e, online[e["event_id"]])[f] for f in FEATURES] for e in kept])
    y = np.array([bool(e["ground_truth"]["is_fraud"]) for e in kept])
    ts = np.array([float(e["event_ts"]) for e in kept])
    return x, y, ts


def fit(seed: int = 42) -> tuple[ServingModel, dict[str, Any]]:
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, roc_auc_score

    events = card_stream(seed)
    cut = split_ts(events)
    x, y, ts = design(events)
    train = ts < cut
    mean, scale = x[train].mean(axis=0), x[train].std(axis=0)
    scale[scale == 0] = 1.0
    lr = LogisticRegression(max_iter=2000)
    lr.fit((x[train] - mean) / scale, y[train])
    params = {
        "features": list(FEATURES),
        "mean": [round(float(v), 10) for v in mean],
        "scale": [round(float(v), 10) for v in scale],
        "coef": [round(float(v), 8) for v in lr.coef_[0]],
        "intercept": round(float(lr.intercept_[0]), 8),
    }
    model = ServingModel(
        version="m7-logistic-" + sha256_hex(canonical_json(params))[:12],
        train={
            "seed": seed,
            "split_ts": cut,
            "train_events": int(train.sum()),
            "train_fraud": int(y[train].sum()),
        },
        **params,
    )
    test = ~train
    p = np.array([model.probability(dict(zip(FEATURES, row, strict=True))) for row in x[test]])
    metrics = {
        "test_events": int(test.sum()),
        "test_fraud": int(y[test].sum()),
        "test_roc_auc": round(float(roc_auc_score(y[test], p)), 6),
        "test_pr_auc": round(float(average_precision_score(y[test], p)), 6),
        "test_mean_probability": round(float(p.mean()), 6),
    }
    return model, metrics
