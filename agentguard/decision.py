"""Minimal expected-cost decision policy: approve, step up (ask the human), or decline.

With fraud probability ``p``, amount ``A`` (currency units) and ``CostConfig`` (c_r review,
c_f friction, c_d false decline, s step-up catch rate):

    approve : p * A
    step_up : c_r + (1 - p) * c_f + p * (1 - s) * A
    decline : (1 - p) * c_d

The cheapest action wins, subject to a *floor* set by a hard rule (a decline rule cannot be
overridden by a cheap approve) and an optional ``min_step_up_probability`` that keeps
low-score payments approved (X3 calibrates it to the friction budget).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from contracts.policy import Action, CostConfig, Decision, ReasonTrace

SEVERITY = {Action.APPROVE: 0, Action.STEP_UP: 1, Action.DECLINE: 2}


def stricter(a: Action | None, b: Action | None) -> Action | None:
    if a is None:
        return b
    if b is None:
        return a
    return a if SEVERITY[a] >= SEVERITY[b] else b


class CostPolicy:
    def __init__(
        self,
        cost: CostConfig,
        *,
        min_step_up_probability: float = 0.0,
        version: str = "agentguard-cost-1",
    ) -> None:
        self.cost = cost
        self.min_step_up_probability = float(min_step_up_probability)
        self.version = version

    def expected_costs(self, p: float, amount_cents: int) -> dict[str, float]:
        c, a = self.cost, amount_cents / 100.0
        return {
            "approve": p * a,
            "step_up": c.review_cost
            + (1 - p) * c.friction_cost
            + p * (1 - c.step_up_catch_rate) * a,
            "decline": (1 - p) * c.decline_cost,
        }

    def decide(self, probability: float, amount_cents: int, context: Mapping[str, Any]) -> Decision:
        p = min(1.0, max(0.0, float(probability)))
        costs = self.expected_costs(p, amount_cents)
        floor: Action | None = context.get("floor")
        if p < self.min_step_up_probability:
            best = Action.APPROVE
        else:
            best = Action(min(costs, key=lambda k: (costs[k], SEVERITY[Action(k)])))
        action = stricter(best, floor) or best
        reasons: list[ReasonTrace] = list(context.get("reasons", []))
        reasons.append(
            ReasonTrace(
                "decision",
                "floor" if action is not best else "lowest_expected_cost",
                f"{action.value}: p={p:.4f}, amount={amount_cents}c, "
                + ", ".join(f"{k}={v:.2f}" for k, v in costs.items()),
                score=p,
            )
        )
        return Decision(
            action=action,
            probability=p,
            amount_cents=int(amount_cents),
            expected_cost=costs,
            reasons=reasons,
            policy_version=self.version,
        )
