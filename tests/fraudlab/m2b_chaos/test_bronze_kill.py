"""Acceptance 1 (fake broker): kill the bronze consumer mid-batch, restart, replay: silver is
exactly the produced events, once each, identical to a run that never crashed."""

from __future__ import annotations

import pytest


def _assert_exactly_once(report, df, events, baseline_hash, h):
    assert report.dbt_failed == []
    assert len(df) == len(events) == df["event_id"].nunique()
    assert set(df["event_id"]) == {e["event_id"] for e in events}
    assert h == baseline_hash


@pytest.mark.parametrize(
    ("stage", "nth"),
    [
        ("before_write", 3),  # batch read, nothing written
        ("after_file", 2),  # mid-write: some of the batch's day files written, others not
        ("before_commit", 4),  # whole batch written, offsets not committed
        ("after_commit", 2),  # committed, journal/stats not updated
    ],
)
def test_one_kill_mid_batch_gives_exactly_once_silver(
    stage, nth, stream, killer, run_until_done, silver_of, baseline, events, tmp_path
):
    kills = run_until_done(stream(), tmp_path, lambda: killer(stage, nth))
    assert kills == 1
    _, _, base_hash = silver_of(baseline["root"])
    report, df, h = silver_of(tmp_path)
    _assert_exactly_once(report, df, events, base_hash, h)


def test_repeated_kills_at_every_stage(
    stream, killer, run_until_done, silver_of, baseline, events, tmp_path
):
    stages = iter(["before_write", "after_file", "before_commit", "after_commit"] * 4)
    kills = run_until_done(stream(), tmp_path, lambda: killer(next(stages, "never"), 2), 16)
    assert kills == 16
    _, _, base_hash = silver_of(baseline["root"])
    report, df, h = silver_of(tmp_path)
    _assert_exactly_once(report, df, events, base_hash, h)


def test_redelivery_after_a_kill_shows_up_in_bronze_and_is_removed_in_silver(
    stream, killer, run_until_done, silver_of, events, tmp_path
):
    from streaming.bronze_sink import read_bronze

    run_until_done(stream(), tmp_path, lambda: killer("before_commit", 2), batch_size=500)
    bronze = read_bronze(tmp_path / "bronze")
    report, df, _ = silver_of(tmp_path)
    # at-least-once below silver: the killed batch was written, re-delivered and written again
    # (under a different batch split, so a different file); silver removes every extra copy
    assert len(bronze) > len(events)
    assert report.duplicates_removed == len(bronze) - len(events)
    assert len(df) == len(events)


def test_a_kill_while_writing_a_file_leaves_no_partial_parquet(
    stream, killer, run_until_done, tmp_path
):
    import pyarrow.parquet as pq

    run_until_done(stream(), tmp_path, lambda: killer("file_written_not_published", 2))
    files = sorted((tmp_path / "bronze").rglob("*.parquet"))
    assert files
    for f in files:
        pq.read_metadata(f)  # every visible file is complete
    assert not list((tmp_path / "bronze").rglob("*.tmp"))  # leftovers cleaned on restart
