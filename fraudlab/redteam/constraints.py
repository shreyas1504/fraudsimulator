"""What a realistic attacker can change about one card transaction, and how that maps to features.

Pre-registration: docs/preregistration/m6-redteam.md. Allowed changes:

- amount within +/- ``amount_rel`` (default 20%),
- time of day shifted by up to ``max_hour_shift`` hours (default 6),
- merchant category moved to an allowed neighbour category (a stated map in the config),
- the purchase split into up to ``max_parts`` equal parts (default 3).

Everything describing the card's history stays as it was. The one exception is what a split
itself creates: part ``j`` (0-based) is seen after parts ``0..j-1``, so its velocity counts rise by
``j``, the card counts as seen, the device/IP/country are no longer new, and a card without history
now has the earlier parts as history (equal parts, so the median ratio is 1). An online feature
store would compute exactly these, so the attacker cannot avoid them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

_FIRST_SEEN = ("new_country_for_card", "new_device_for_card", "new_ip_for_card")
_VELOCITY = ("card_tx_count_1h", "card_tx_count_24h")
_REQUIRED = (
    "log_amount",
    "hour_sin",
    "hour_cos",
    "card_seen_before",
    "amount_vs_card_median_30d",
    "has_card_history",
    *_FIRST_SEEN,
    *_VELOCITY,
)


@dataclass(frozen=True)
class Constraints:
    amount_rel: float = 0.2
    max_hour_shift: float = 6.0
    max_parts: int = 3
    neighbours: dict[str, list[str]] = field(default_factory=dict)

    def allowed(self, orig: str) -> list[str]:
        """The original category first, then its neighbours."""
        return [orig, *[c for c in self.neighbours.get(orig, []) if c != orig]]


@dataclass(frozen=True)
class FeatureLayout:
    names: list[str]
    col: dict[str, int]
    categories: list[str]
    mcc_cols: np.ndarray

    @classmethod
    def from_names(cls, names: list[str]) -> FeatureLayout:
        col = {n: i for i, n in enumerate(names)}
        missing = [n for n in _REQUIRED if n not in col]
        if missing:
            raise ValueError(f"feature layout is missing {missing}")
        cats = [n[4:] for n in names if n.startswith("mcc_")]
        return cls(list(names), col, cats, np.array([col[f"mcc_{c}"] for c in cats], dtype=int))

    def category_of(self, x: np.ndarray) -> str:
        return self.categories[int(np.argmax(x[self.mcc_cols]))]

    def category_index(self, X: np.ndarray) -> np.ndarray:
        return np.argmax(np.atleast_2d(X)[:, self.mcc_cols], axis=1)


def check_params(cons: Constraints, orig_mcc: str, f: float, h: float, mcc: str, k: int) -> bool:
    """True when (amount factor, hour shift, category, parts) is within the attacker's limits."""
    eps = 1e-9
    return bool(
        1.0 - cons.amount_rel - eps <= f <= 1.0 + cons.amount_rel + eps
        and abs(h) <= cons.max_hour_shift + eps
        and mcc in cons.allowed(orig_mcc)
        and float(k).is_integer()
        and 1 <= int(k) <= cons.max_parts
    )


def apply_batch(
    layout: FeatureLayout,
    X: np.ndarray,
    f: np.ndarray,
    h: np.ndarray,
    mcc_idx: np.ndarray,
    k: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Feature rows for every part of every candidate, and the candidate each row belongs to.

    Rows come grouped by part (all part-0 rows, then part-1 rows of candidates with k > 1, ...).
    """
    X = np.atleast_2d(np.asarray(X, dtype=float))
    f, h = np.asarray(f, dtype=float), np.asarray(h, dtype=float)
    mcc_idx, k = np.asarray(mcc_idx, dtype=int), np.asarray(k, dtype=int)
    c = layout.col
    base = X.copy()
    amount = np.expm1(X[:, c["log_amount"]])
    base[:, c["log_amount"]] = np.log1p(amount * f / k)
    angle = np.arctan2(X[:, c["hour_sin"]], X[:, c["hour_cos"]]) + 2 * np.pi * h / 24.0
    base[:, c["hour_sin"]], base[:, c["hour_cos"]] = np.sin(angle), np.cos(angle)
    base[:, layout.mcc_cols] = 0.0
    base[np.arange(len(X)), layout.mcc_cols[mcc_idx]] = 1.0
    hist = X[:, c["has_card_history"]] == 1
    ratio = c["amount_vs_card_median_30d"]
    base[hist, ratio] = X[hist, ratio] * f[hist] / k[hist]
    rows, owner = [base], [np.arange(len(X))]
    for j in range(1, int(k.max(initial=1))):
        m = k > j
        r = base[m].copy()
        for v in _VELOCITY:
            r[:, c[v]] += j
        r[:, c["card_seen_before"]] = 1.0
        for v in _FIRST_SEEN:
            r[:, c[v]] = 0.0
        no_hist = X[m, c["has_card_history"]] != 1
        r[no_hist, c["has_card_history"]] = 1.0
        r[no_hist, ratio] = 1.0
        rows.append(r)
        owner.append(np.flatnonzero(m))
    return np.vstack(rows), np.concatenate(owner)


def apply_params(
    layout: FeatureLayout, x: np.ndarray, f: float, h: float, mcc: str, k: int
) -> np.ndarray:
    """The ``k`` feature rows (one per part, in order) of one candidate."""
    rows, _ = apply_batch(
        layout,
        x[None, :],
        np.array([f]),
        np.array([h]),
        np.array([layout.categories.index(mcc)]),
        np.array([k]),
    )
    return rows
