"""Detector interface: every model in the zoo and every firewall behavior model obeys it."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

import numpy as np

from . import CONTRACT_VERSION


@runtime_checkable
class Detector(Protocol):
    name: str
    contract_version: str

    def fit(self, X: Any, y: Any, sample_weight: Any = None) -> Detector: ...

    def predict_proba(self, X: Any) -> np.ndarray:
        """Shape (n, 2); column 1 is P(fraud); every value in [0, 1]; rows sum to 1."""
        ...


def check_detector_contract(detector: Detector, X: Any, y: Any) -> None:
    """Reusable interface contract test (M3 runs it on every model). Raises AssertionError."""
    assert getattr(detector, "name", ""), "detector needs a non-empty .name"
    assert detector.contract_version == CONTRACT_VERSION, "contract_version mismatch"
    fitted = detector.fit(X, y)
    assert fitted is detector or fitted is not None, "fit must return the detector"
    proba = np.asarray(detector.predict_proba(X))
    assert proba.shape == (len(X), 2), f"predict_proba shape {proba.shape} != ({len(X)}, 2)"
    assert np.isfinite(proba).all(), "predict_proba must be finite"
    assert ((proba >= 0) & (proba <= 1)).all(), "predict_proba values must be in [0, 1]"
    assert np.allclose(proba.sum(axis=1), 1.0, atol=1e-6), "predict_proba rows must sum to 1"
