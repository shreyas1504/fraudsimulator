"""Pluggable state for the firewall: nonces, budgets, behaviour history, velocity.

``MemoryStateStore`` is the default (single process). ``RedisStateStore`` shares state across
processes; tests run it on fakeredis, so no server is needed to develop or reproduce.
"""

from agentguard.state.base import StateStore
from agentguard.state.memory import MemoryStateStore
from agentguard.state.redis_store import RedisStateStore

__all__ = ["MemoryStateStore", "RedisStateStore", "StateStore"]
