"""The StateStore contract. Both implementations must give identical results for any call
sequence (tests/agentguard/x2_firewall/test_state_store.py)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class StateStore(Protocol):
    def add_once(self, key: str, ttl_s: int | None = None) -> bool:
        """Atomically mark ``key`` as seen. True if it was not seen before."""
        ...

    def incr(self, key: str, by: int = 1) -> int:
        """Add ``by`` to an integer counter (0 if absent); return the new value."""
        ...

    def get_int(self, key: str) -> int: ...

    def sadd(self, key: str, member: str) -> bool:
        """Add to a set. True if the member is new."""
        ...

    def sismember(self, key: str, member: str) -> bool: ...

    def scard(self, key: str) -> int: ...

    def push(self, key: str, value: float, max_len: int) -> None:
        """Append to a bounded list of recent values (oldest dropped beyond ``max_len``)."""
        ...

    def values(self, key: str) -> list[float]: ...

    def add_ts(self, key: str, ts: float) -> None:
        """Record an event time (for windowed counts)."""
        ...

    def count_since(self, key: str, since: float) -> int:
        """Number of recorded times >= ``since``."""
        ...

    def count_between(self, key: str, since: float, until: float) -> int:
        """Number of recorded times in [``since``, ``until``] (robust to out-of-order input)."""
        ...
