"""Online features keep one watermark per Kafka partition (ADR-017), so a consumer reading one
partition ahead of another never drops the other partition's on-time events as too late."""

from __future__ import annotations

import fakeredis

from fraudlab.features.definitions import ALLOWED_LATENESS_SECONDS
from fraudlab.features.online_redis import OnlineFeatureStore


def _e(i, card, ts):
    return {
        "event_id": f"e{i}",
        "event_ts": ts,
        "card_id": card,
        "device_id": "d",
        "amount_cents": 1000,
    }


def test_partitions_have_independent_watermarks():
    store = OnlineFeatureStore(fakeredis.FakeRedis())
    far = 10 * ALLOWED_LATENESS_SECONDS
    assert store.process(_e(1, "a", 1e9 + far), partition=0) is not None
    # partition 1 is far behind partition 0 in event time, but on time for itself
    assert store.process(_e(2, "b", 1e9), partition=1) is not None
    # within partition 0 the same gap is too late
    assert store.process(_e(3, "c", 1e9), partition=0) is None


def test_without_a_partition_the_single_watermark_is_unchanged():
    store = OnlineFeatureStore(fakeredis.FakeRedis())
    far = 10 * ALLOWED_LATENESS_SECONDS
    assert store.process(_e(1, "a", 1e9 + far)) is not None
    assert store.process(_e(2, "b", 1e9)) is None
    assert store.watermark_key == "feat:watermark"
