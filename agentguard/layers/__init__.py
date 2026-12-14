"""Firewall layers. Each one evaluates a payment and reports what it saw:

- L1 ``CryptoLayer``: signatures, cart-to-intent binding, key ownership, expiry, nonce replay.
- L2 ``PolicyLayer``: policy-as-code rules from YAML (intent limits, budgets, velocity, lists).
- L3 ``IntentLayer``: rules-first check that the cart is what the user asked for, plus a scan
  of untrusted page content for injected instructions; an LLM judge is an optional plug-in.
- L4 ``BehaviorLayer``: a behavioural model over in-process session history.
"""

from agentguard.layers.base import CheckContext, LayerResult

__all__ = ["CheckContext", "LayerResult"]
