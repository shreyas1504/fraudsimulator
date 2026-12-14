"""Acceptance 6: StateStore contract tests, identical on the memory store and fakeredis."""

from __future__ import annotations

import fakeredis
import pytest

from agentguard.state import MemoryStateStore, RedisStateStore, StateStore


def stores():
    return [MemoryStateStore(), RedisStateStore(fakeredis.FakeRedis(), prefix="t:")]


def script(s: StateStore) -> list:
    out = []
    out.append(s.add_once("nonce:a"))
    out.append(s.add_once("nonce:a"))
    out.append(s.add_once("nonce:b"))
    out.append(s.incr("spent:i1", 1499))
    out.append(s.incr("spent:i1", 1499))
    out.append(s.get_int("spent:i1"))
    out.append(s.get_int("spent:missing"))
    out.append(s.sadd("dev:u1", "d1"))
    out.append(s.sadd("dev:u1", "d1"))
    out.append(s.sadd("dev:u1", "d2"))
    out.append(s.sismember("dev:u1", "d2"))
    out.append(s.sismember("dev:u1", "d9"))
    out.append(s.scard("dev:u1"))
    for v in (3.0, 1.0, 2.0, 5.0):
        s.push("amt:u1", v, max_len=3)
    out.append(sorted(s.values("amt:u1")))
    for ts in (100.0, 130.0, 170.0, 200.0):
        s.add_ts("vel:a1", ts)
    out.append(s.count_since("vel:a1", 150.0))
    out.append(s.count_since("vel:a1", 0.0))
    out.append(s.count_since("vel:none", 0.0))
    out.append(s.count_between("vel:a1", 120.0, 180.0))  # window excludes the later 200.0
    out.append(s.count_between("vel:a1", 100.0, 100.0))
    out.append(s.count_between("vel:none", 0.0, 1e9))
    return out


@pytest.mark.parametrize("store", stores(), ids=["memory", "fakeredis"])
def test_store_follows_the_contract(store):
    assert isinstance(store, StateStore)
    assert script(store) == [
        True,
        False,
        True,
        1499,
        2998,
        2998,
        0,
        True,
        False,
        True,
        True,
        False,
        2,
        [1.0, 2.0, 5.0],
        2,
        4,
        0,
        2,
        1,
        0,
    ]


def test_memory_and_redis_give_identical_results():
    a, b = stores()
    assert script(a) == script(b)


def test_firewall_decisions_are_identical_on_both_stores(sim, context_for):
    from agentguard import Firewall
    from agentguard.sim import Simulator

    other = Simulator(sim.config, seed=9)
    stream = other.generate(150)
    out = []
    for store in stores():
        fw = Firewall.default(keys=other.key_registry, state=store)
        out.append(
            [
                fw.check(s.intent, sub.cart, context_for(s, sub)).action
                for s in stream
                for sub in s.submissions
            ]
        )
    assert out[0] == out[1]
    assert len(set(out[0])) == 3  # not vacuous: approvals, step-ups and declines all occur
