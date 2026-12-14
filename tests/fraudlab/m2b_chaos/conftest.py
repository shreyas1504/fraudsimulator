"""Chaos: the bronze consumer dies mid-batch and is restarted; silver must be exactly once."""

from __future__ import annotations

import pytest

from fraudlab.data.simulator import load_config, simulate

SMALL = {"days": 3, "entities": {"n_customers": 250, "n_merchants": 60}}


class Killed(BaseException):
    """Stands in for SIGKILL: not an Exception, so nothing in the sink can catch it."""


@pytest.fixture(scope="session")
def events():
    return simulate(load_config(overrides=SMALL), seed=17).events


@pytest.fixture
def stream(events):
    """A fresh in-memory topic holding the events (with the default faults)."""
    from streaming.broker import InMemoryBroker
    from streaming.producer import publish

    def _make():
        b = InMemoryBroker()
        b.create_topic("transactions", 3)
        b.create_topic("transactions.dlq", 1)
        publish(b.producer(), "transactions", events, seed=8)
        return b

    return _make


@pytest.fixture
def killer():
    """fail_hook that kills the consumer at the n-th time it reaches ``stage``."""

    def _make(stage, nth=1, every=False):
        seen = {"n": 0}

        def hook(s):
            if s == stage:
                seen["n"] += 1
                if seen["n"] == nth or (every and seen["n"] % nth == 0):
                    raise Killed(f"killed at {stage} #{seen['n']}")

        return hook

    return _make


@pytest.fixture
def run_until_done():
    """Run a sink, restarting it (new object, same consumer group) after every kill."""
    from streaming.bronze_sink import BronzeSink

    def _run(broker, root, hook_factory=None, max_restarts=50, batch_size=400):
        kills = 0
        while True:
            sink = BronzeSink(
                broker.consumer("bronze", ["transactions"]),
                broker.producer(),
                root / "bronze",
                batch_size=batch_size,
                fail_hook=hook_factory() if hook_factory and kills < max_restarts else None,
                quarantine_root=root / "quarantine",
            )
            try:
                sink.run_until_idle()
                return kills
            except Killed:
                kills += 1

    return _run


@pytest.fixture(scope="session")
def baseline(events, tmp_path_factory):
    """Silver and gold from a run with no crash."""
    from pipeline.lakehouse import build_lake
    from streaming.broker import InMemoryBroker
    from streaming.bronze_sink import BronzeSink
    from streaming.producer import publish

    root = tmp_path_factory.mktemp("baseline")
    b = InMemoryBroker()
    b.create_topic("transactions", 3)
    b.create_topic("transactions.dlq", 1)
    publish(b.producer(), "transactions", events, seed=8)
    BronzeSink(
        b.consumer("bronze", ["transactions"]),
        b.producer(),
        root / "bronze",
        batch_size=400,
        quarantine_root=root / "quarantine",
    ).run_until_idle()
    return {"root": root, "report": build_lake(root)}


@pytest.fixture
def silver_of():
    from pipeline.daily import frame_hash
    from pipeline.lakehouse import build_lake, connect

    def _silver(root):
        report = build_lake(root)
        con = connect(root)
        try:
            df = con.execute(
                "select * exclude (kafka_partition, kafka_offset, partition_watermark) "
                "from silver_events"
            ).df()
        finally:
            con.close()
        return report, df, frame_hash(df, ["event_id"])

    return _silver
