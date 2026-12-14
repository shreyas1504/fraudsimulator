"""DecisionPolicy interface: approve / step-up (human confirms) / decline, with a reason trace."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable


class Action(StrEnum):
    APPROVE = "approve"
    STEP_UP = "step_up"
    DECLINE = "decline"


@dataclass(frozen=True)
class ReasonTrace:
    layer: str
    rule: str
    detail: str
    score: float | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"layer": self.layer, "rule": self.rule, "detail": self.detail}
        if self.score is not None:
            d["score"] = self.score
        return d


@dataclass(frozen=True)
class CostConfig:
    """Costs in currency units (not cents): c_r, c_f, c_d and the step-up catch rate s."""

    review_cost: float
    friction_cost: float
    decline_cost: float
    step_up_catch_rate: float
    currency: str = "USD"

    def __post_init__(self) -> None:
        for name in ("review_cost", "friction_cost", "decline_cost"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")
        if not 0.0 <= self.step_up_catch_rate <= 1.0:
            raise ValueError("step_up_catch_rate must be in [0, 1]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_cost": self.review_cost,
            "friction_cost": self.friction_cost,
            "decline_cost": self.decline_cost,
            "step_up_catch_rate": self.step_up_catch_rate,
            "currency": self.currency,
        }


@dataclass(frozen=True)
class Decision:
    action: Action
    probability: float
    amount_cents: int
    expected_cost: dict[str, float]
    reasons: list[ReasonTrace] = field(default_factory=list)
    policy_version: str | None = None
    latency_ms: float | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "action": self.action.value,
            "probability": self.probability,
            "amount_cents": self.amount_cents,
            "expected_cost": dict(self.expected_cost),
            "reasons": [r.to_dict() for r in self.reasons],
        }
        if self.policy_version is not None:
            d["policy_version"] = self.policy_version
        if self.latency_ms is not None:
            d["latency_ms"] = self.latency_ms
        return d


@runtime_checkable
class DecisionPolicy(Protocol):
    def decide(self, probability: float, amount_cents: int, context: Mapping[str, Any]) -> Decision:
        """Pick the lowest expected-cost action. Pure and deterministic."""
        ...
