"""Acceptance 1 on a real broker (apache/kafka, KRaft) and a real Redis 7.2, via testcontainers.

Skipped when Docker is not available, so CI without Docker runs the in-memory versions only.
"""

from __future__ import annotations

import socket
import time
import uuid

import pytest

pytestmark = pytest.mark.integration


def _docker_ok() -> bool:
    try:
        import docker

        docker.from_env().ping()
        return True
    except Exception:
        return False


if not _docker_ok():
    pytest.skip("Docker is not available", allow_module_level=True)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def kafka_bootstrap():
    from testcontainers.core.container import DockerContainer

    from streaming.broker import KAFKA_IMAGE, kafka_kraft_env

    port = _free_port()
    c = DockerContainer(KAFKA_IMAGE).with_bind_ports(9092, port)
    for k, v in kafka_kraft_env(f"localhost:{port}").items():
        c = c.with_env(k, v)
    with c:
        bootstrap = f"localhost:{port}"
        from streaming.broker import KafkaBroker

        deadline = time.time() + 90
        while True:
            try:
                KafkaBroker(bootstrap).create_topic(f"probe-{uuid.uuid4().hex[:6]}", 1)
                break
            except Exception:
                if time.time() > deadline:
                    raise
                time.sleep(1)
        yield bootstrap


@pytest.fixture(scope="module")
def redis_client():
    from redis import Redis
    from testcontainers.core.container import DockerContainer

    from streaming.broker import REDIS_IMAGE

    port = _free_port()
    with DockerContainer(REDIS_IMAGE).with_bind_ports(6379, port):
        client = Redis(host="localhost", port=port)
        deadline = time.time() + 30
        while True:
            try:
                client.ping()
                break
            except Exception:
                if time.time() > deadline:
                    raise
                time.sleep(0.5)
        yield client


def test_real_kafka_bronze_and_dlq(kafka_bootstrap, events, tmp_path):
    from streaming.broker import KafkaBroker
    from streaming.bronze_sink import BronzeSink, read_bronze
    from streaming.producer import FaultConfig, publish

    topic = f"tx-{uuid.uuid4().hex[:8]}"
    dlq = f"{topic}.dlq"
    b = KafkaBroker(kafka_bootstrap)
    b.create_topic(topic, 3)
    b.create_topic(dlq, 1)
    rep = publish(
        b.producer(),
        topic,
        events,
        seed=5,
        faults=FaultConfig(duplicate_rate=0.01, malformed_rate=0.005),
    )
    assert sum(b.end_offsets(topic).values()) == rep.messages
    sink = BronzeSink(
        b.consumer("bronze-it", [topic]), b.producer(), tmp_path, batch_size=800, dlq_topic=dlq
    )
    sink.run_until_idle(max_empty_polls=3)
    df = read_bronze(tmp_path)
    assert df["event_id"].nunique() == len(events)
    assert len(df) == len(events) + rep.duplicates
    assert sum(b.end_offsets(dlq).values()) == rep.malformed
    assert b.committed("bronze-it", topic) == b.end_offsets(topic)
    kinds = [j[0] for j in sink.journal]
    assert all(kinds[i - 1] in ("write", "dlq") for i, k in enumerate(kinds) if k == "commit")


def test_real_kafka_and_real_redis_feature_parity(kafka_bootstrap, redis_client, events):
    from fraudlab.features.offline_duckdb import offline_features
    from fraudlab.features.online_redis import OnlineFeatureStore
    from streaming.broker import KafkaBroker
    from streaming.feature_consumer import FeatureConsumer
    from streaming.producer import FaultConfig, publish

    topic = f"tx-{uuid.uuid4().hex[:8]}"
    b = KafkaBroker(kafka_bootstrap)
    b.create_topic(topic, 3)
    b.create_topic(f"{topic}.dlq", 1)
    publish(
        b.producer(),
        topic,
        events,
        seed=9,
        faults=FaultConfig(duplicate_rate=0.01, malformed_rate=0.005),
    )
    fc = FeatureConsumer(
        b.consumer("features-it", [topic]),
        b.producer(),
        OnlineFeatureStore(redis_client, namespace=topic),
        batch_size=800,
        dlq_topic=f"{topic}.dlq",
    )
    fc.run_until_idle(max_empty_polls=3)
    by_id = {e["event_id"]: e for e in events}
    # Large fetches from one partition can run far ahead of another in event time. Each partition
    # keeps its own watermark (ADR-017), so that skew drops nothing: every event is processed once,
    # and the features equal the offline definition applied per partition in the order consumed.
    assert fc.stats["too_late"] == 0
    assert sorted(fc.processed) == sorted(by_id)
    expected = {}
    for part in sorted(set(fc.partition_of.values())):
        order = [by_id[i] for i in fc.processed if fc.partition_of[i] == part]
        expected.update(offline_features(order))
    assert fc.features == expected
