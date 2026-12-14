"""Broker abstraction: an in-memory fake (CI) and Apache Kafka via confluent-kafka (local docker).

Both expose the same small interface: ``create_topic``, ``producer().send/flush``,
``consumer(group, topics).poll_batch/commit/close``, ``end_offsets`` and ``committed``. Offsets
are committed explicitly (no auto-commit), which is what at-least-once delivery needs.
"""

from __future__ import annotations

import time
import zlib
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

KAFKA_IMAGE = "apache/kafka:3.9.0"  # Apache-2.0; Redpanda is BSL and rejected by `make doctor`
REDIS_IMAGE = "redis:7.2-alpine"  # BSD; Redis > 7.2 is RSAL/SSPL


def kafka_kraft_env(advertised: str) -> dict[str, str]:
    """Single-node KRaft settings for the apache/kafka image, advertising ``advertised``."""
    return {
        "KAFKA_NODE_ID": "1",
        "KAFKA_PROCESS_ROLES": "broker,controller",
        "KAFKA_LISTENERS": "PLAINTEXT://:9092,CONTROLLER://:9093",
        "KAFKA_ADVERTISED_LISTENERS": f"PLAINTEXT://{advertised}",
        "KAFKA_CONTROLLER_LISTENER_NAMES": "CONTROLLER",
        "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP": "CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT",
        "KAFKA_CONTROLLER_QUORUM_VOTERS": "1@localhost:9093",
        "KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR": "1",
        "KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR": "1",
        "KAFKA_TRANSACTION_STATE_LOG_MIN_ISR": "1",
        "KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS": "0",
        "KAFKA_NUM_PARTITIONS": "3",
    }


@dataclass(frozen=True)
class Record:
    topic: str
    partition: int
    offset: int
    key: bytes | None
    value: bytes
    headers: dict[str, str] = field(default_factory=dict)


Offsets = dict[tuple[str, int], int]  # (topic, partition) -> next offset to read


# ----------------------------------------------------------------------------- in-memory fake


class InMemoryBroker:
    """Partitioned topics, key-hash partitioning and per-group committed offsets, in memory.

    ``offset_base`` is every partition's log start offset (as in a Kafka topic whose older records
    have been deleted by retention): the first record gets that offset, and a new consumer group
    starts there. Daily ingests use it so offsets keep growing across days, as in one topic.
    """

    def __init__(self, offset_base: int = 0) -> None:
        if offset_base < 0:
            raise ValueError("offset_base must be >= 0")
        self.base = offset_base
        self.topics: dict[str, list[list[Record]]] = {}
        self._committed: dict[tuple[str, str], dict[int, int]] = defaultdict(dict)
        self._rr = 0
        self._sent = 0
        self.send_seq: dict[tuple[str, int, int], int] = {}  # (topic, partition, offset) -> order

    def create_topic(self, name: str, partitions: int = 3) -> None:
        self.topics.setdefault(name, [[] for _ in range(partitions)])

    def partition_for(self, topic: str, key: bytes | None) -> int:
        n = len(self.topics[topic])
        if key is None:
            self._rr += 1
            return self._rr % n
        return zlib.crc32(key) % n

    def producer(self) -> InMemoryProducer:
        return InMemoryProducer(self)

    def consumer(self, group: str, topics: list[str]) -> InMemoryConsumer:
        return InMemoryConsumer(self, group, topics)

    def end_offsets(self, topic: str) -> dict[int, int]:
        return {p: self.base + len(recs) for p, recs in enumerate(self.topics[topic])}

    def committed(self, group: str, topic: str) -> dict[int, int]:
        return dict(self._committed[(group, topic)])

    def messages(self, topic: str, partition: int | None = None) -> list[Record]:
        parts = self.topics[topic] if partition is None else [self.topics[topic][partition]]
        return [r for recs in parts for r in recs]


class InMemoryProducer:
    def __init__(self, broker: InMemoryBroker) -> None:
        self.b = broker

    def send(
        self, topic: str, key: bytes | None, value: bytes, headers: dict[str, str] | None = None
    ) -> None:
        if topic not in self.b.topics:
            self.b.create_topic(topic)
        p = self.b.partition_for(topic, key)
        log = self.b.topics[topic][p]
        offset = self.b.base + len(log)
        log.append(Record(topic, p, offset, key, value, dict(headers or {})))
        self.b.send_seq[(topic, p, offset)] = self.b._sent
        self.b._sent += 1

    def flush(self) -> None:
        return None


class InMemoryConsumer:
    """Resumes from the group's committed offsets. Polls return records across partitions in the
    order they were sent (a consumer keeping up with a live stream). A real consumer working
    through a backlog can read one partition far ahead of another in event time; the Docker
    integration test covers that case."""

    def __init__(self, broker: InMemoryBroker, group: str, topics: list[str]) -> None:
        self.b, self.group = broker, group
        self.pos: dict[tuple[str, int], int] = {}
        for t in topics:
            committed = broker._committed[(group, t)]
            for p in range(len(broker.topics[t])):
                self.pos[(t, p)] = committed.get(p, broker.base)

    def poll_batch(self, max_records: int = 500, timeout: float = 0.0) -> list[Record]:
        out: list[Record] = []
        while len(out) < max_records:
            heads = [
                (self.b.send_seq[(t, p, off)], t, p)
                for (t, p), off in self.pos.items()
                if off - self.b.base < len(self.b.topics[t][p])
            ]
            if not heads:
                break
            _, t, p = min(heads)
            out.append(self.b.topics[t][p][self.pos[(t, p)] - self.b.base])
            self.pos[(t, p)] += 1
        return out

    def commit(self, offsets: Offsets) -> None:
        for (t, p), off in offsets.items():
            self.b._committed[(self.group, t)][p] = off

    def close(self) -> None:
        return None


# ----------------------------------------------------------------------------- Apache Kafka


class KafkaBroker:  # pragma: no cover - exercised by the Docker integration tests
    def __init__(self, bootstrap: str) -> None:
        self.bootstrap = bootstrap

    def _conf(self, **extra: Any) -> dict[str, Any]:
        return {"bootstrap.servers": self.bootstrap, **extra}

    def create_topic(self, name: str, partitions: int = 3) -> None:
        from confluent_kafka import KafkaError, KafkaException
        from confluent_kafka.admin import AdminClient, NewTopic

        admin = AdminClient(self._conf())
        fut = admin.create_topics([NewTopic(name, num_partitions=partitions, replication_factor=1)])
        try:
            fut[name].result(timeout=30)
        except KafkaException as e:
            if e.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise

    def producer(self) -> KafkaProducer:
        return KafkaProducer(
            self._conf(**{"enable.idempotence": True, "acks": "all", "linger.ms": 5})
        )

    def consumer(self, group: str, topics: list[str]) -> KafkaConsumer:
        return KafkaConsumer(
            self._conf(
                **{
                    "group.id": group,
                    "enable.auto.commit": False,
                    "auto.offset.reset": "earliest",
                }
            ),
            topics,
        )

    def _partitions(self, topic: str) -> list[int]:
        from confluent_kafka.admin import AdminClient

        md = AdminClient(self._conf()).list_topics(topic, timeout=30)
        return sorted(md.topics[topic].partitions)

    def end_offsets(self, topic: str) -> dict[int, int]:
        from confluent_kafka import Consumer, TopicPartition

        c = Consumer(self._conf(**{"group.id": f"offsets-probe-{time.time_ns()}"}))
        try:
            return {
                p: c.get_watermark_offsets(TopicPartition(topic, p), timeout=30)[1]
                for p in self._partitions(topic)
            }
        finally:
            c.close()

    def committed(self, group: str, topic: str) -> dict[int, int]:
        from confluent_kafka import Consumer, TopicPartition

        c = Consumer(self._conf(**{"group.id": group, "enable.auto.commit": False}))
        try:
            tps = c.committed(
                [TopicPartition(topic, p) for p in self._partitions(topic)], timeout=30
            )
            return {tp.partition: tp.offset for tp in tps if tp.offset >= 0}
        finally:
            c.close()


class KafkaProducer:  # pragma: no cover - exercised by the Docker integration tests
    def __init__(self, conf: dict[str, Any]) -> None:
        from confluent_kafka import Producer

        self._p = Producer(conf)
        self._errors: list[str] = []

    def _cb(self, err: Any, _msg: Any) -> None:
        if err is not None:
            self._errors.append(str(err))

    def send(
        self, topic: str, key: bytes | None, value: bytes, headers: dict[str, str] | None = None
    ) -> None:
        while True:
            try:
                self._p.produce(
                    topic,
                    value=value,
                    key=key,
                    headers=list((headers or {}).items()),
                    on_delivery=self._cb,
                )
                break
            except BufferError:
                self._p.poll(0.1)
        self._p.poll(0)

    def flush(self) -> None:
        self._p.flush(60)
        if self._errors:
            raise RuntimeError(f"kafka delivery failed: {self._errors[:3]}")


class KafkaConsumer:  # pragma: no cover - exercised by the Docker integration tests
    def __init__(self, conf: dict[str, Any], topics: list[str]) -> None:
        from confluent_kafka import Consumer

        self._c = Consumer(conf)
        self._c.subscribe(topics)
        self._assigned = False

    def poll_batch(self, max_records: int = 500, timeout: float = 1.0) -> list[Record]:
        deadline = time.time() + 30
        while True:
            msgs = self._c.consume(num_messages=max_records, timeout=timeout)
            if msgs or self._assigned or time.time() > deadline:
                break
            self._assigned = bool(self._c.assignment())
        self._assigned = self._assigned or bool(msgs)
        out = []
        for m in msgs:
            if m.error():
                continue
            headers = {
                k: (v.decode() if isinstance(v, bytes) else v) for k, v in (m.headers() or [])
            }
            out.append(Record(m.topic(), m.partition(), m.offset(), m.key(), m.value(), headers))
        return out

    def commit(self, offsets: Offsets) -> None:
        from confluent_kafka import TopicPartition

        if offsets:
            self._c.commit(
                offsets=[TopicPartition(t, p, o) for (t, p), o in offsets.items()],
                asynchronous=False,
            )

    def close(self) -> None:
        self._c.close()
