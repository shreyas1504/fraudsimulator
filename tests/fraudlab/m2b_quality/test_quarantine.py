"""Acceptance 2: a bad batch lands in quarantine and the run still completes."""

from __future__ import annotations

import copy

import duckdb

from streaming.broker import InMemoryBroker
from streaming.bronze_sink import BronzeSink, read_bronze, read_quarantine
from streaming.schemas import serialize


def _run(tmp_path, batches):
    broker = InMemoryBroker()
    broker.create_topic("transactions", 1)
    broker.create_topic("transactions.dlq", 1)
    p = broker.producer()
    for batch in batches:
        for e in batch:
            p.send(
                "transactions", e["card_id"].encode() if e.get("card_id") else b"k", serialize(e)
            )
    p.flush()
    sink = BronzeSink(
        broker.consumer("bronze", ["transactions"]),
        broker.producer(),
        tmp_path / "bronze",
        batch_size=10,
        quarantine_root=tmp_path / "quarantine",
    )
    stats = sink.run_until_idle()
    return broker, sink, stats


def test_a_bad_batch_is_quarantined_and_the_run_completes(tmp_path, events):
    good1, good2 = events[:10], events[20:30]
    bad = [copy.deepcopy(e) for e in events[10:20]]
    for e in bad:
        e["amount_cents"] = 0
    broker, _sink, stats = _run(tmp_path, [good1, bad, good2])
    assert stats["quarantined"] == 10 and stats["written"] == 20 and stats["batches"] == 3
    assert broker.committed("bronze", "transactions") == broker.end_offsets("transactions")
    q = read_quarantine(tmp_path / "quarantine")
    assert sorted(q["event_id"]) == sorted(e["event_id"] for e in bad)
    assert q["reasons"].str.contains("amount_positive").all()
    assert set(read_bronze(tmp_path / "bronze")["event_id"]) == {
        e["event_id"] for e in good1 + good2
    }


def test_a_mixed_batch_splits_rows_not_batches(tmp_path, events):
    batch = [copy.deepcopy(e) for e in events[:10]]
    batch[3]["currency"] = "XXX"
    batch[8]["geo"]["lat"] = 99.0
    _, _, stats = _run(tmp_path, [batch])
    assert stats["quarantined"] == 2 and stats["written"] == 8
    q = read_quarantine(tmp_path / "quarantine")
    assert set(q["event_id"]) == {batch[3]["event_id"], batch[8]["event_id"]}
    assert {"kafka_partition", "kafka_offset", "payload", "reasons"} <= set(q.columns)


def test_quarantine_is_empty_frame_when_nothing_failed(tmp_path, events):
    _, _, stats = _run(tmp_path, [events[:10]])
    assert stats["quarantined"] == 0
    assert read_quarantine(tmp_path / "quarantine").empty


def test_lake_report_counts_contract_quarantine(lake):
    assert lake["report"].contract_quarantined == 0
    path = (lake["root"] / "bronze").as_posix()
    assert duckdb.sql(f"select count(*) from read_parquet('{path}/*/*.parquet')").fetchone()[0] > 0
