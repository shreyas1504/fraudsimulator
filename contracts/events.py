"""The shared ``payment_attempt`` event: card transactions and agent sessions, one schema."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import SCHEMA_VERSION
from .validate import validate

# The seven AgentPay-Bench attack types, mapped to OWASP Top 10 for LLM Applications (2025
# numbering: LLM01 prompt injection, LLM06 excessive agency, LLM10 unbounded consumption) and
# MITRE ATLAS technique ids. Revisit when either taxonomy is revised.
ATTACK_TYPES = (
    "prompt_injection",
    "mandate_tampering",
    "replay",
    "hijacked_credentials",
    "scope_creep_split",
    "typosquat_merchant",
    "runaway_retry",
)
ATTACK_TAXONOMY: dict[str, dict[str, list[str]]] = {
    "prompt_injection": {"owasp_llm": ["LLM01"], "mitre_atlas": ["AML.T0051"]},
    "mandate_tampering": {"owasp_llm": ["LLM06"], "mitre_atlas": ["AML.T0043"]},
    "replay": {"owasp_llm": ["LLM06"], "mitre_atlas": ["AML.T0049"]},
    "hijacked_credentials": {"owasp_llm": ["LLM06"], "mitre_atlas": ["AML.T0012"]},
    "scope_creep_split": {"owasp_llm": ["LLM06"], "mitre_atlas": ["AML.T0048"]},
    "typosquat_merchant": {"owasp_llm": ["LLM01"], "mitre_atlas": ["AML.T0052"]},
    "runaway_retry": {"owasp_llm": ["LLM10"], "mitre_atlas": ["AML.T0029"]},
}

_OPTIONAL = ("card_id", "agent_context", "ground_truth")


@dataclass(frozen=True)
class PaymentAttempt:
    event_id: str
    event_ts: float
    source: str
    customer_id: str
    merchant_id: str
    merchant_category: str
    amount_cents: int
    currency: str
    channel: str
    device_id: str
    ip: str
    geo: dict[str, Any]
    card_id: str | None = None
    agent_context: dict[str, Any] | None = None
    ground_truth: dict[str, Any] | None = None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "schema_version": self.schema_version,
            "event_type": "payment_attempt",
            "event_id": self.event_id,
            "event_ts": self.event_ts,
            "source": self.source,
            "customer_id": self.customer_id,
            "merchant_id": self.merchant_id,
            "merchant_category": self.merchant_category,
            "amount_cents": self.amount_cents,
            "currency": self.currency,
            "channel": self.channel,
            "device_id": self.device_id,
            "ip": self.ip,
            "geo": dict(self.geo),
        }
        for key in _OPTIONAL:
            value = getattr(self, key)
            if value is not None:
                d[key] = value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PaymentAttempt:
        validate(d, "payment_attempt")
        fields = {k: v for k, v in d.items() if k not in ("event_type",)}
        return cls(**fields)

    def without_ground_truth(self) -> PaymentAttempt:
        """What a detector or firewall is allowed to see."""
        return PaymentAttempt(**{**self.__dict__, "ground_truth": None})
