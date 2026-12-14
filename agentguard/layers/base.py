"""What a layer sees (``CheckContext``) and what it returns (``LayerResult``)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from contracts.mandate import Mandate
from contracts.policy import Action, Decision, ReasonTrace


@dataclass
class CheckContext:
    intent: Mandate
    cart: Mandate
    context: Mapping[str, Any]
    now: float
    intent_hash: str
    cart_hash: str

    @property
    def amount_cents(self) -> int:
        return self.cart.cart.total_cents if self.cart.cart is not None else 0

    def get(self, key: str, default: Any = None) -> Any:
        return self.context.get(key, default)


@dataclass
class LayerResult:
    layer: str
    floor: Action | None = None  # a hard minimum action (rules)
    probability: float | None = None  # a soft fraud probability (models)
    reasons: list[ReasonTrace] = field(default_factory=list)
    stop: bool = False  # nothing after this layer can be trusted (L1 failures)

    def fire(self, rule: str, detail: str, action: Action, score: float | None = None) -> None:
        from agentguard.decision import stricter

        self.floor = stricter(self.floor, action)
        self.reasons.append(ReasonTrace(self.layer, rule, detail, score))

    def ok(self, rule: str, detail: str) -> None:
        self.reasons.append(ReasonTrace(self.layer, f"{rule}_ok", detail))


class Layer(Protocol):
    name: str

    def evaluate(self, ctx: CheckContext, state) -> LayerResult: ...

    def commit(self, ctx: CheckContext, decision: Decision, state) -> None:
        """Update state after the decision (budgets, history). Called for every decision."""
        ...
