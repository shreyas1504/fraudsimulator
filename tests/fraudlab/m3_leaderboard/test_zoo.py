"""Acceptance 1: every model in the zoo passes the detector contract."""

from __future__ import annotations

import numpy as np
import pytest
from fraudlab.models.zoo import (
    MODEL_NAMES,
    SEARCH_SPACES,
    PriorScorer,
    make_detector,
    sample_configs,
)

from contracts import CONTRACT_VERSION
from contracts.detector import Detector, check_detector_contract


def test_zoo_has_the_five_preregistered_models():
    assert MODEL_NAMES == (
        "logreg",
        "random_forest",
        "xgboost",
        "lightgbm",
        "isolation_forest",
    )
    assert set(SEARCH_SPACES) == set(MODEL_NAMES)


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_every_model_passes_the_detector_contract(name, xy):
    X, y = xy
    det = make_detector(name, sample_configs(name, 1, seed=0)[0], seed=1)
    assert isinstance(det, Detector)
    assert det.contract_version == CONTRACT_VERSION
    check_detector_contract(det, X, y)


@pytest.mark.parametrize("name", MODEL_NAMES)
def test_every_model_is_deterministic_for_a_seed(name, xy):
    X, y = xy
    cfg = sample_configs(name, 1, seed=0)[0]
    a = make_detector(name, cfg, seed=7).fit(X, y).predict_proba(X)
    b = make_detector(name, cfg, seed=7).fit(X, y).predict_proba(X)
    np.testing.assert_array_equal(a, b)


def test_supervised_models_beat_chance_on_easy_data(xy):
    from fraudlab.eval.bootstrap import average_precision

    X, y = xy
    for name in ("logreg", "random_forest", "xgboost", "lightgbm"):
        det = make_detector(name, sample_configs(name, 1, seed=0)[0], seed=1).fit(X, y)
        assert average_precision(y, det.predict_proba(X)[:, 1]) > 0.5, name


def test_isolation_forest_ignores_labels(xy):
    X, y = xy
    cfg = sample_configs("isolation_forest", 1, seed=0)[0]
    a = make_detector("isolation_forest", cfg, seed=3).fit(X, y).predict_proba(X)
    b = make_detector("isolation_forest", cfg, seed=3).fit(X, 1 - y).predict_proba(X)
    np.testing.assert_array_equal(a, b)
    # strictly monotone map: no artificial ties from clipping
    raw = make_detector("isolation_forest", cfg, seed=3).fit(X, y)
    assert len(np.unique(raw.predict_proba(X)[:, 1])) > len(X) * 0.9


def test_prior_scorer_passes_contract_and_predicts_the_training_prior(xy):
    X, y = xy
    det = PriorScorer()
    check_detector_contract(det, X, y)
    np.testing.assert_allclose(det.predict_proba(X[:5])[:, 1], y.mean())


def test_sample_weight_is_accepted(xy):
    X, y = xy
    w = np.where(y == 1, 5.0, 1.0)
    for name in MODEL_NAMES:
        cfg = sample_configs(name, 1, seed=0)[0]
        proba = make_detector(name, cfg, seed=1).fit(X, y, sample_weight=w).predict_proba(X)
        assert proba.shape == (len(X), 2)


def test_search_budget_is_equal_seeded_and_distinct():
    for name in MODEL_NAMES:
        a = sample_configs(name, 8, seed=42)
        assert a == sample_configs(name, 8, seed=42)
        assert len(a) == 8
        assert len({tuple(sorted(c.items(), key=str)) for c in a}) == 8, name
    assert sample_configs("xgboost", 8, seed=42) != sample_configs("xgboost", 8, seed=43)


def test_unknown_model_and_oversized_budget_are_errors():
    with pytest.raises(KeyError):
        make_detector("deep_net", {}, seed=0)
    with pytest.raises(ValueError):
        sample_configs("logreg", 10_000, seed=0)
    with pytest.raises(KeyError):
        make_detector("logreg", {"not_a_param": 1}, seed=0)
