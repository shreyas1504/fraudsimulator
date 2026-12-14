"""In-process StateStore (default)."""

from __future__ import annotations

import bisect
from collections import defaultdict, deque


class MemoryStateStore:
    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._ints: dict[str, int] = defaultdict(int)
        self._sets: dict[str, set[str]] = defaultdict(set)
        self._lists: dict[str, deque[float]] = {}
        self._ts: dict[str, list[float]] = defaultdict(list)

    def add_once(self, key: str, ttl_s: int | None = None) -> bool:
        # TTL is advisory here: simulated time, not wall time, drives expiry checks in L1
        if key in self._seen:
            return False
        self._seen.add(key)
        return True

    def incr(self, key: str, by: int = 1) -> int:
        self._ints[key] += by
        return self._ints[key]

    def get_int(self, key: str) -> int:
        return self._ints.get(key, 0)

    def sadd(self, key: str, member: str) -> bool:
        s = self._sets[key]
        if member in s:
            return False
        s.add(member)
        return True

    def sismember(self, key: str, member: str) -> bool:
        s = self._sets.get(key)
        return s is not None and member in s

    def scard(self, key: str) -> int:
        s = self._sets.get(key)
        return len(s) if s else 0

    def push(self, key: str, value: float, max_len: int) -> None:
        q = self._lists.get(key)
        if q is None or q.maxlen != max_len:
            q = deque(q or (), maxlen=max_len)
            self._lists[key] = q
        q.append(float(value))

    def values(self, key: str) -> list[float]:
        return list(self._lists.get(key, ()))

    def add_ts(self, key: str, ts: float) -> None:
        bisect.insort(self._ts[key], float(ts))

    def count_since(self, key: str, since: float) -> int:
        xs = self._ts.get(key)
        if not xs:
            return 0
        return len(xs) - bisect.bisect_left(xs, float(since))

    def count_between(self, key: str, since: float, until: float) -> int:
        xs = self._ts.get(key)
        if not xs:
            return 0
        return bisect.bisect_right(xs, float(until)) - bisect.bisect_left(xs, float(since))
