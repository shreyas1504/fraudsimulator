"""Input drift monitor: the population stability index (PSI) of one model input over the last
``window`` scored events against a reference sample (the training period).

    PSI = sum_b (o_b - r_b) * ln(o_b / r_b)

over ``bins`` reference-quantile bins, with every share floored at ``EPS`` so an empty bin is
finite. PSI above 0.25 is the usual rule of thumb for a significant shift.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence

import numpy as np

EPS = 1e-4


class DriftMonitor:
    def __init__(
        self,
        reference: Sequence[float],
        window: int = 500,
        bins: int = 10,
        threshold: float = 0.25,
    ) -> None:
        ref = np.asarray(reference, float)
        if ref.size < bins:
            raise ValueError("the reference sample needs at least one value per bin")
        self.edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)[1:-1]))
        self.ref_share = self._shares(ref)
        self.window = window
        self.threshold = threshold
        self.recent: deque[int] = deque(maxlen=window)
        self.counts = np.zeros(len(self.edges) + 1, int)

    def _shares(self, values: np.ndarray) -> np.ndarray:
        counts = np.bincount(
            np.searchsorted(self.edges, values, side="right"), minlength=len(self.edges) + 1
        )
        return np.maximum(counts / max(len(values), 1), EPS)

    def observe(self, value: float) -> float | None:
        """Add one value; the PSI of the current window once it is full, else None."""
        b = int(np.searchsorted(self.edges, value, side="right"))
        if len(self.recent) == self.window:
            self.counts[self.recent[0]] -= 1
        self.recent.append(b)
        self.counts[b] += 1
        if len(self.recent) < self.window:
            return None
        share = np.maximum(self.counts / self.window, EPS)
        return float(np.sum((share - self.ref_share) * np.log(share / self.ref_share)))

    def alerting(self, psi: float | None) -> bool:
        return psi is not None and psi > self.threshold
