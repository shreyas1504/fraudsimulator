"""AgentPay-Bench taxonomy: the seven attack types, their OWASP LLM Top 10 and MITRE ATLAS tags,
and the layer the X3 hypothesis expects to catch each (a stated prior, not a result)."""

from __future__ import annotations

from contracts.events import ATTACK_TAXONOMY, ATTACK_TYPES

LAYERS = ("L1", "L2", "L3", "L4")

# docs/preregistration/x3-eval.md, Hypothesis.
EXPECTED_LAYER: dict[str, str] = {
    "prompt_injection": "L3",
    "mandate_tampering": "L1",
    "replay": "L1",
    "hijacked_credentials": "L4",
    "scope_creep_split": "L2",
    "typosquat_merchant": "L3",
    "runaway_retry": "L4",
}

assert tuple(EXPECTED_LAYER) == ATTACK_TYPES


def tags(attack_type: str) -> dict[str, list[str]]:
    """OWASP LLM Top 10 and MITRE ATLAS tags of an attack type (from contracts.events)."""
    return {k: list(v) for k, v in ATTACK_TAXONOMY[attack_type].items()}


def table() -> list[dict[str, object]]:
    return [
        {"attack_type": t, "expected_layer": EXPECTED_LAYER[t], **tags(t)} for t in ATTACK_TYPES
    ]
