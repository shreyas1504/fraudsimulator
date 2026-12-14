"""Acceptance 1 on a real broker: the bronze sink process is killed mid-batch (os._exit, as from
SIGKILL), restarted, and silver holds every produced event exactly once."""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import uuid

import pytest

pytestmark = pytest.mark.integration


def _docker_ok() -> bool:
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


@pytest.fixture(scope="module")
def kafka_bootstrap():
    if not _docker_ok():
        pytest.skip("docker unavailable")
    from testcontainers.core.container import DockerContainer

    from streaming.broker import KAFKA_IMAGE, KafkaBroker, kafka_kraft_env

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    c = DockerContainer(KAFKA_IMAGE).with_bind_ports(9092, port)
    for k, v in kafka_kraft_env(f"localhost:{port}").items():
        c = c.with_env(k, v)
    with c:
        bootstrap = f"localhost:{port}"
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


def _sink(bootstrap, topic, bronze, *extra):
    return subprocess.run(
        [sys.executable, "-m", "streaming.chaos", "--bootstrap", bootstrap, "--topic", topic,
         "--bronze", str(bronze), "--batch", "300", *extra],
        capture_output=True, text=True, timeout=300,
    )  # fmt: skip


def test_real_kafka_sink_killed_mid_batch_restarts_to_exactly_once_silver(
    kafka_bootstrap, events, tmp_path
):
    from pipeline.lakehouse import build_lake, connect
    from streaming.broker import KafkaBroker
    from streaming.producer import publish

    topic = f"chaos-{uuid.uuid4().hex[:8]}"
    b = KafkaBroker(kafka_bootstrap)
    b.create_topic(topic, 3)
    b.create_topic(f"{topic}.dlq", 1)
    publish(b.producer(), topic, events, seed=8)
    bronze = tmp_path / "bronze"

    died = _sink(kafka_bootstrap, topic, bronze, "--die-at", "before_commit", "--die-nth", "3")
    assert died.returncode == 137, died.stderr[-2000:]
    assert b.committed("bronze", topic) != b.end_offsets(topic)  # it really stopped mid-stream

    restarted = _sink(kafka_bootstrap, topic, bronze)
    assert restarted.returncode == 0, restarted.stderr[-2000:]
    assert b.committed("bronze", topic) == b.end_offsets(topic)

    report = build_lake(tmp_path)
    con = connect(tmp_path)
    try:
        ids = [r[0] for r in con.execute("select event_id from silver_events").fetchall()]
    finally:
        con.close()
    assert report.dbt_failed == []
    assert len(ids) == len(set(ids)) == len(events)
    assert set(ids) == {e["event_id"] for e in events}
    assert report.duplicates_removed > 0  # the killed batch was written and then re-delivered
