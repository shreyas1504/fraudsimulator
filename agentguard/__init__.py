"""AgentGuard: an open-source firewall and benchmark for AI-agent payments.

This package is the *product* (SDK, firewall, simulator, benchmark). The evidence
base that shows its numbers can be trusted lives in the sibling package
``fraudlab``. Owned by claude-a; see ``.agents/tasks/``.

Demo data (a simulated user's signed intent and cart, and the key registry):

>>> from agentguard.sim import Simulator
>>> sim = Simulator(seed=42)
>>> s = sim.generate(1, benign_only=True)[0]
>>> intent, cart, now = s.intent, s.submissions[0].cart, s.submissions[0].event.event_ts

Three lines to check an agent payment (the README example):

>>> from agentguard import Firewall
>>> fw = Firewall.default(keys=sim.key_registry)
>>> fw.check(intent, cart, {"event_ts": now}).action.value
'approve'
"""

__version__ = "0.0.1"

from agentguard.firewall import Firewall, context_from_event

__all__ = ["Firewall", "__version__", "context_from_event"]
