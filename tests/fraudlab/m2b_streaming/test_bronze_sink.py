"""Bronze sink: N unique events land, duplicates kept, malformed to the DLQ, commit after write."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from streaming.bronze_sink import BronzeSink, read_bronze
from streaming.producer import FaultConfig, publish

FAULTS = FaultConfig(duplicate_rate=0.01, late_rate=0.03, malformed_rate=0.005)


def run_sink(broker, root, **kw):
    sink = BronzeSink(
        broker.consumer("bronze", ["transactions"]), broker.producer(), root, batch_size=700, **kw
    )
    sink.run_until_idle()
    return sink


@pytest.fixture
def produced(events, broker):
    return publish(broker.producer(), "transactions", events, seed=5, faults=FAULTS)


def test_every_event_lands_once_or_more_and_duplicates_are_kept(events, broker, produced, tmp_path):
    run_sink(broker, tmp_path)
    df = read_bronze(tmp_path)
    assert df["event_id"].nunique() == len(events)
    assert len(df) == len(events) + produced.duplicates
    assert set(df["event_id"]) == {e["event_id"] for e in events}


def test_malformed_go_to_the_dlq_not_bronze(broker, produced, tmp_path):
    sink = run_sink(broker, tmp_path)
    dlq = broker.messages("transactions.dlq")
    assert len(dlq) == produced.malformed == sink.stats["malformed"]
    assert all(r.headers.get("dlq_reason") for r in dlq)
    assert all(r.headers.get("source_offset") is not None for r in dlq)


def test_bronze_is_partitioned_by_event_date(broker, produced, tmp_path):
    run_sink(broker, tmp_path)
    df = read_bronze(tmp_path)
    days = {d.name for d in tmp_path.iterdir() if d.is_dir()}
    assert days == {f"event_date={d}" for d in df["event_date"].astype(str).unique()}
    derived = df["event_ts"].apply(lambda t: datetime.fromtimestamp(t, tz=UTC).date())
    assert (derived.astype(str) == df["event_date"].astype(str)).all()


def test_offsets_are_committed_only_after_the_write(broker, produced, tmp_path):
    sink = run_sink(broker, tmp_path)
    kinds = [j[0] for j in sink.journal]
    assert kinds and kinds[-1] == "commit"
    for i, entry in enumerate(sink.journal):
        if entry[0] == "commit":
            assert kinds[i - 1] in ("write", "dlq"), sink.journal[: i + 1]
    assert broker.committed("bronze", "transactions") == broker.end_offsets("transactions")


def test_crash_after_write_before_commit_loses_nothing(events, broker, produced, tmp_path):
    calls = {"n": 0}

    def crash_once(stage):
        if stage == "before_commit" and calls["n"] == 0:
            calls["n"] += 1
            raise RuntimeError("simulated crash")

    with pytest.raises(RuntimeError):
        run_sink(broker, tmp_path, fail_hook=crash_once)
    assert broker.committed("bronze", "transactions") == {}
    run_sink(broker, tmp_path)  # a new consumer in the same group resumes from the last commit
    df = read_bronze(tmp_path)
    assert df["event_id"].nunique() == len(events)  # at least once: nothing lost
    assert len(df) >= len(events) + produced.duplicates


def test_crash_before_write_commits_nothing(events, broker, produced, tmp_path):
    def crash(stage):
        if stage == "before_write":
            raise RuntimeError("simulated crash")

    with pytest.raises(RuntimeError):
        run_sink(broker, tmp_path, fail_hook=crash)
    assert broker.committed("bronze", "transactions") == {}
    assert read_bronze(tmp_path).empty
    run_sink(broker, tmp_path)
    assert read_bronze(tmp_path)["event_id"].nunique() == len(events)
