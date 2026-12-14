"""Acceptance 1 (both stores): DuckDB offline and Redis online give the hand-built values."""

from __future__ import annotations

import fakeredis

from fraudlab.features.definitions import RETENTION_SECONDS
from fraudlab.features.offline_duckdb import offline_features
from fraudlab.features.online_redis import OnlineFeatureStore


def test_offline_duckdb_matches_hand_built_cases(case, checker):
    _, events, expected = case
    checker(offline_features(events), expected)


def test_online_redis_matches_hand_built_cases(case, checker):
    _, events, expected = case
    store = OnlineFeatureStore(fakeredis.FakeRedis())
    checker(store.replay(events), expected)


def test_online_store_evicts_beyond_retention(make_event):
    r = fakeredis.FakeRedis()
    store = OnlineFeatureStore(r)
    events = [make_event(f"e{i}", i * 86400.0) for i in range(60)]  # one payment a day for 60 days
    store.replay(events)
    kept = r.zcard(store.key("c1"))
    assert kept <= RETENTION_SECONDS / 86400 + 2
    assert kept >= 30


def test_online_store_is_keyed_per_card_with_namespace(make_event):
    r = fakeredis.FakeRedis()
    store = OnlineFeatureStore(r, namespace="t1")
    store.process(make_event("a", 0, card="X"))
    assert r.exists("t1:card:X")
