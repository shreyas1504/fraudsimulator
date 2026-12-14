"""Three-way decision policy (approve / step up / decline) behind ``contracts.policy.DecisionPolicy``.

Two modes, both searched on validation (pre-registration m4-decision):

- ``expected_cost``: the cheapest action by expected cost, using the calibrated probability and
  the payment amount (amount-aware; no free parameters beyond the costs).
- ``thresholds``: probability cut-offs, approve below ``t_step``, step up up to ``t_decline``,
  decline above. ``t_step == t_decline`` is the single approve/decline threshold.

``search_three_way`` evaluates the expected-cost rule and every pair of candidate cut-offs (the
best single threshold among them) on validation and keeps the cheapest, so the chosen policy is
never worse than the best single threshold on validation, by construction.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from contracts.policy import Action, CostConfig, Decision, ReasonTrace
from fraudlab.decision.costs import ACTIONS, action_costs, cheapest, expected_costs, realized_costs

MODES = ("expected_cost", "thresholds")


class ThreeWayPolicy:
    def __init__(
        self,
        cost: CostConfig,
        mode: str = "expected_cost",
        t_step: float | None = None,
        t_decline: float | None = None,
        calibrator: Any = None,
        version: str = "fraudlab-m4-1",
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if mode == "thresholds" and (t_step is None or t_decline is None or t_step > t_decline):
            raise ValueError("thresholds mode needs t_step <= t_decline")
        self.cost = cost
        self.mode = mode
        self.t_step = t_step
        self.t_decline = t_decline
        self.calibrator = calibrator
        self.version = version

    def _prob(self, p: np.ndarray) -> np.ndarray:
        p = np.asarray(p, float)
        if self.calibrator is not None:
            p = self.calibrator.transform(p)
        return np.clip(p, 0.0, 1.0)

    def actions(self, p: np.ndarray, amount: np.ndarray) -> np.ndarray:
        """Vectorised action codes (0 approve, 1 step up, 2 decline); amounts in currency units."""
        q = self._prob(p)
        if self.mode == "expected_cost":
            return cheapest(q, amount, self.cost)
        return np.where(q >= self.t_decline, 2, np.where(q >= self.t_step, 1, 0))

    def decide(self, probability: float, amount_cents: int, context: Mapping[str, Any]) -> Decision:
        q = float(self._prob(np.array([probability]))[0])
        amount = amount_cents / 100.0
        code = int(self.actions(np.array([probability]), np.array([amount]))[0])
        ec = {
            k: float(v[0])
            for k, v in expected_costs(np.array([q]), np.array([amount]), self.cost).items()
        }
        action = Action(ACTIONS[code])
        if self.mode == "expected_cost":
            detail = (
                f"lowest expected cost: {action.value} {ec[action.value]:.2f} {self.cost.currency}"
            )
        else:
            detail = f"p={q:.4f} vs cut-offs step {self.t_step:.4f} / decline {self.t_decline:.4f}"
        return Decision(
            action=action,
            probability=q,
            amount_cents=int(amount_cents),
            expected_cost=ec,
            reasons=[ReasonTrace("cost_policy", self.mode, detail, score=q)],
            policy_version=self.version,
        )

    def describe(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "t_step": self.t_step,
            "t_decline": self.t_decline,
            "costs": self.cost.to_dict(),
            "version": self.version,
        }


def best_single_threshold(
    y: np.ndarray, p: np.ndarray, amount: np.ndarray, cost: CostConfig
) -> tuple[float, float]:
    """Approve/decline cut-off (decline when p >= t) with the lowest total cost; inf = approve all."""
    table = action_costs(y, amount, cost)
    p = np.asarray(p, float)
    order = np.argsort(-p, kind="mergesort")
    ps = p[order]
    ends = np.r_[np.flatnonzero(np.diff(ps)), len(ps) - 1]
    approve_total = table[:, 0].sum()
    declined = np.cumsum(table[order, 2])[ends]
    approved_removed = np.cumsum(table[order, 0])[ends]
    totals = np.r_[approve_total, approve_total - approved_removed + declined]
    best = int(np.argmin(totals))
    t = float("inf") if best == 0 else float(ps[ends[best - 1]])
    return t, float(totals[best])


def _candidates(p: np.ndarray, n: int, extra: list[float]) -> np.ndarray:
    levels = 1.0 - np.geomspace(1e-4, 1.0, n)
    qs = np.quantile(p, np.clip(levels, 0, 1))
    return np.unique(np.r_[qs, extra, 0.0, np.inf])


def search_three_way(
    y: np.ndarray,
    p: np.ndarray,
    amount: np.ndarray,
    cost: CostConfig,
    single_threshold: float,
    n_candidates: int = 150,
    calibrator: Any = None,
) -> tuple[ThreeWayPolicy, dict[str, Any]]:
    """Cheapest of the expected-cost rule and all cut-off pairs, on the given (validation) rows.

    ``p`` is already calibrated; ``calibrator`` is only attached to the returned policy.
    """
    p = np.asarray(p, float)
    table = action_costs(y, amount, cost)
    ec_cost = float(realized_costs(cheapest(p, amount, cost), y, amount, cost).sum())

    cands = _candidates(p, n_candidates, [single_threshold])
    order = np.argsort(p, kind="mergesort")
    ps = p[order]
    cum = np.vstack([np.zeros(3), np.cumsum(table[order], axis=0)])  # cum[i] = first i rows
    idx = np.searchsorted(ps, cands, side="left")  # rows with p < t
    i1, i2 = np.meshgrid(idx, idx, indexing="ij")
    total = cum[i1, 0] + (cum[i2, 1] - cum[i1, 1]) + (cum[-1, 2] - cum[i2, 2])
    total = np.where(i1 <= i2, total, np.inf)
    a, b = np.unravel_index(int(np.argmin(total)), total.shape)
    thr_cost = float(total[a, b])

    if ec_cost <= thr_cost:
        pol = ThreeWayPolicy(cost, "expected_cost", calibrator=calibrator)
        chosen, val_cost = "expected_cost", ec_cost
    else:
        pol = ThreeWayPolicy(
            cost, "thresholds", float(cands[a]), float(cands[b]), calibrator=calibrator
        )
        chosen, val_cost = "thresholds", thr_cost
    return pol, {
        "chosen": chosen,
        "validation_cost": val_cost,
        "expected_cost_rule_cost": ec_cost,
        "best_cutoff_pair_cost": thr_cost,
        "best_cutoffs": [float(cands[a]), float(cands[b])],
        "n_candidates": len(cands),
    }
