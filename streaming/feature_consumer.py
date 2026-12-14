"""Feature consumer: updates Redis velocity features in event time, idempotently.

Per batch: parse (malformed -> dead-letter topic), skip event ids already seen (a Redis SET NX
key per event id, kept for the retention horizon, so re-deliveries after a crash and producer
duplicates are no-ops), compute and store features with ``OnlineFeatureStore`` (too-late events
-> dead-letter topic), then commit the offsets.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fraudlab.features.definitions import RETENTION_SECONDS, Features
from fraudlab.features.online_redis import OnlineFeatureStore
from streaming.bronze_sink import DLQ_TOPIC, next_offsets, send_to_dlq
from streaming.schemas import MalformedEvent, parse_event


class FeatureConsumer:
    def __init__(
        self,
        consumer: Any,
        producer: Any,
        store: OnlineFeatureStore,
        batch_size: int = 5000,
        dlq_topic: str = DLQ_TOPIC,
        fail_hook: Callable[[str], None] | None = None,
        poll_timeout: float = 1.0,
    ) -> None:
        self.consumer, self.producer, self.store = consumer, producer, store
        self.batch_size, self.dlq_topic = batch_size, dlq_topic
        self.fail_hook, self.poll_timeout = fail_hook, poll_timeout
        self.processed: list[str] = []
        self.partition_of: dict[str, int] = {}  # event_id -> Kafka partition it was read from
        # optional hook (record, event, features or None if too late), e.g. to time each event
        self.on_processed: Callable[[Any, dict[str, Any], Any], None] | None = None
        self.features: dict[str, Features] = {}
        self.journal: list[tuple[Any, ...]] = []
        self.stats = {
            "records": 0,
            "processed": 0,
            "duplicates": 0,
            "malformed": 0,
            "too_late": 0,
            "not_card": 0,  # agent events: the online store is keyed by card (offline gold covers them)
        }

    def _seen_key(self, event_id: str) -> str:
        return f"{self.store.ns}:seen:{event_id}"

    def run_once(self) -> int:
        records = self.consumer.poll_batch(self.batch_size, self.poll_timeout)
        if not records:
            return 0
        bad = []
        for r in records:
            try:
                e = parse_event(r.value)
            except MalformedEvent as m:
                bad.append((r, m.reason))
                self.stats["malformed"] += 1
                continue
            if not e.get("card_id"):
                self.stats["not_card"] += 1
                continue
            if not self.store.r.set(
                self._seen_key(e["event_id"]), 1, nx=True, ex=int(RETENTION_SECONDS)
            ):
                self.stats["duplicates"] += 1
                continue
            f = self.store.process(e, partition=r.partition)
            if self.on_processed is not None:
                self.on_processed(r, e, f)
            if f is None:
                bad.append((r, "too_late"))
                self.stats["too_late"] += 1
                continue
            self.features[e["event_id"]] = f
            self.processed.append(e["event_id"])
            self.partition_of[e["event_id"]] = r.partition
            self.stats["processed"] += 1
        self.journal.append(("redis", len(records) - len(bad)))
        if bad:
            send_to_dlq(self.producer, self.dlq_topic, bad)
            self.journal.append(("dlq", len(bad)))
        if self.fail_hook:
            self.fail_hook("before_commit")
        offsets = next_offsets(records)
        self.consumer.commit(offsets)
        self.journal.append(("commit", {f"{t}:{p}": o for (t, p), o in sorted(offsets.items())}))
        self.stats["records"] += len(records)
        return len(records)

    def run_until_idle(self, max_empty_polls: int = 1) -> dict[str, int]:
        empty = 0
        while empty < max_empty_polls:
            empty = empty + 1 if self.run_once() == 0 else 0
        return self.stats
