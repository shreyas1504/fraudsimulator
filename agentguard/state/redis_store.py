"""Redis-backed StateStore. Works with any redis-py compatible client (fakeredis in tests)."""

from __future__ import annotations

import os
from typing import Any


class RedisStateStore:
    def __init__(self, client: Any, prefix: str = "agentguard:") -> None:
        self.r = client
        self.p = prefix

    def _k(self, key: str) -> str:
        return self.p + key

    def add_once(self, key: str, ttl_s: int | None = None) -> bool:
        return bool(self.r.set(self._k(key), b"1", nx=True, ex=ttl_s))

    def incr(self, key: str, by: int = 1) -> int:
        return int(self.r.incrby(self._k(key), by))

    def get_int(self, key: str) -> int:
        v = self.r.get(self._k(key))
        return int(v) if v is not None else 0

    def sadd(self, key: str, member: str) -> bool:
        return bool(self.r.sadd(self._k(key), member))

    def sismember(self, key: str, member: str) -> bool:
        return bool(self.r.sismember(self._k(key), member))

    def scard(self, key: str) -> int:
        return int(self.r.scard(self._k(key)))

    def push(self, key: str, value: float, max_len: int) -> None:
        k = self._k(key)
        pipe = self.r.pipeline()
        pipe.rpush(k, repr(float(value)))
        pipe.ltrim(k, -max_len, -1)
        pipe.execute()

    def values(self, key: str) -> list[float]:
        return [float(v) for v in self.r.lrange(self._k(key), 0, -1)]

    def add_ts(self, key: str, ts: float) -> None:
        # unique member per event (across processes) so equal timestamps are all counted
        self.r.zadd(self._k(key), {f"{ts!r}:{os.urandom(8).hex()}": float(ts)})

    def count_since(self, key: str, since: float) -> int:
        return int(self.r.zcount(self._k(key), float(since), "+inf"))

    def count_between(self, key: str, since: float, until: float) -> int:
        return int(self.r.zcount(self._k(key), float(since), float(until)))
