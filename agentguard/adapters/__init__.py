"""Protocol adapters: AP2, x402 and the Agentic Commerce Protocol to and from the canonical
mandate (ADR-026). ``ADAPTERS[name].from_native(payload)`` gives a ``Mandate`` the firewall
checks; ``to_native`` is its exact inverse. Each module's ``SPEC`` records which public spec
version was verified, when, and what the adapter simplifies or cannot express."""

from __future__ import annotations

from types import ModuleType

from agentguard.adapters import acp, ap2, x402

ADAPTERS: dict[str, ModuleType] = {m.PROTOCOL: m for m in (ap2, x402, acp)}

__all__ = ["ADAPTERS", "acp", "ap2", "x402"]
