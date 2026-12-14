"""Feature consumer: Redis features in event time, idempotent on duplicates, DLQ for bad events."""

from __future__ import annotations

import contextlib
import json

import fakeredis

from fraudlab.features.offline_duckdb import offline_features
from fraudlab.features.online_redis import OnlineFeatureStore
from streaming.feature_consumer import FeatureConsumer
from streaming.producer import FaultConfig, publish

FAULTS = FaultConfig(duplicate_rate=0.01, late_rate=0.03, malformed_rate=0.005)


def consume(broker, client=None, group="features"):
    fc = FeatureConsumer(
        broker.consumer(group, ["transactions"]),
        broker.producer(),
        OnlineFeatureStore(client or fakeredis.FakeRedis()),
        batch_size=600,
    )
    fc.run_until_idle()
    return fc


def test_streamed_features_match_offline_on_the_consumed_order(events, broker):
    publish(broker.producer(), "transactions", events, seed=7, faults=FAULTS)
    fc = consume(broker)
    by_id = {e["event_id"]: e for e in events}
    order = [by_id[i] for i in fc.processed]
    assert len(fc.processed) == len(events)  # each event once, duplicates skipped
    assert fc.features == offline_features(order)


def test_duplicates_are_skipped_and_malformed_go_to_the_dlq(events, broker):
    rep = publish(broker.producer(), "transactions", events, seed=7, faults=FAULTS)
    fc = consume(broker)
    assert fc.stats["duplicates"] == rep.duplicates
    assert fc.stats["malformed"] == rep.malformed == len(broker.messages("transactions.dlq"))
    assert broker.committed("features", "transactions") == broker.end_offsets("transactions")
    assert fc.journal[-1][0] == "commit"


def test_too_late_events_go_to_the_dlq(broker, events):
    p = broker.producer()
    first, second, old = (dict(e) for e in events[:3])
    first.update(event_ts=100_000.0, card_id="cX")
    second.update(event_ts=200_000.0, card_id="cX")
    old.update(event_ts=1_000.0, card_id="cX")  # 55 h behind the watermark
    for e in (first, second, old):
        p.send("transactions", b"cX", json.dumps(e).encode())
    p.flush()
    fc = consume(broker)
    reasons = [r.headers["dlq_reason"] for r in broker.messages("transactions.dlq")]
    assert reasons == ["too_late"] and fc.stats["too_late"] == 1


def test_redelivery_after_a_crash_is_idempotent(events, broker):
    publish(broker.producer(), "transactions", events, seed=7, faults=FAULTS)
    client = fakeredis.FakeRedis()
    fc = FeatureConsumer(
        broker.consumer("features", ["transactions"]),
        broker.producer(),
        OnlineFeatureStore(client),
        batch_size=600,
        fail_hook=lambda stage: (
            (_ for _ in ()).throw(RuntimeError("crash")) if stage == "before_commit" else None
        ),
    )
    with contextlib.suppress(RuntimeError):
        fc.run_until_idle()
    first_batch = set(fc.processed)
    fc2 = consume(broker, client)
    assert first_batch and not first_batch & set(fc2.processed)  # re-delivered but skipped
    assert len(first_batch) + len(fc2.processed) == len(events)
