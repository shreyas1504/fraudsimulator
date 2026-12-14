"""Acceptance 2: silver has exactly the unique event ids, reports duplicates removed, and puts
late events in their event-time partition; too-late events are quarantined."""

from __future__ import annotations

import datetime as dt

import duckdb


def test_silver_has_exactly_the_unique_event_ids(lake, events, con):
    ids = {r[0] for r in con.execute("select event_id from silver_events").fetchall()}
    assert ids == {e["event_id"] for e in events}
    rep = lake["report"]
    assert rep.silver_rows == len(events)
    assert rep.duplicates_removed == lake["produced"].duplicates
    assert rep.bronze_rows == len(events) + 1 + lake["produced"].duplicates


def test_too_late_events_are_quarantined_not_dropped(lake, con, too_late_event):
    rows = con.execute("select event_id, arrival_class from silver_late_quarantine").fetchall()
    assert rows == [(too_late_event["event_id"], "too_late")]
    assert lake["report"].too_late_quarantined == 1


def test_late_events_land_in_their_event_time_partition(lake):
    rep = lake["report"]
    assert rep.late_events > 0
    path = (lake["root"] / "silver" / "events").as_posix()
    df = duckdb.sql(
        f"select event_ts, event_date, arrival_class from read_parquet('{path}/*/*.parquet', "
        "hive_partitioning = true)"
    ).df()
    expected = df["event_ts"].apply(lambda t: dt.datetime.fromtimestamp(t, tz=dt.UTC).date())
    assert (
        expected == df["event_date"].apply(lambda d: d if isinstance(d, dt.date) else d.date())
    ).all()
    assert (df["arrival_class"] == "late").sum() == rep.late_events


def test_silver_enforces_the_schema(con):
    types = dict(
        con.execute("select column_name, column_type from (describe silver_events)").fetchall()
    )
    assert types["event_ts"] == "DOUBLE"
    assert types["amount_cents"] == "BIGINT"
    assert types["is_fraud"] == "BOOLEAN"
    assert types["event_date"] == "DATE"


def test_dedup_keeps_the_earliest_delivery(con):
    bad = con.execute(
        """
        select count(*) from silver_events s
        join (select event_id, kafka_partition, min(kafka_offset) as first_offset
              from stg_bronze_events group by 1, 2) b using (event_id)
        where s.kafka_offset <> b.first_offset
        """
    ).fetchone()[0]
    assert bad == 0
