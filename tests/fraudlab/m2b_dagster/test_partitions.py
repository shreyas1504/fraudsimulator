"""Acceptance 1-3: a partition materializes, reruns are identical, a three-day backfill succeeds."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from pipeline.orchestration import ASSET_KEYS, output_hashes


def test_a_full_partition_materializes(run, lab, days, materialized):
    result = run(days[2])
    assert result.success
    assert materialized(result) == set(ASSET_KEYS)
    lake = Path(lab.lake_root)
    assert any((lake / "bronze" / f"event_date={days[2]}").glob("*.parquet"))
    decisions = pd.read_parquet(lake / "ml" / days[2] / "decisions.parquet")
    assert set(decisions["action"]) <= {"approve", "step_up", "decline"}
    assert (decisions["event_date"].astype(str) == days[2]).all()


def test_asset_checks_ran_and_passed(run, days):
    evals = run(days[2]).get_asset_check_evaluations()
    names = {e.check_name for e in evals}
    assert {"null_rate", "amount_range", "freshness", "row_count_anomaly", "label_delay"} <= names
    assert all(e.passed for e in evals)


def test_rerunning_a_partition_gives_identical_output_hashes(run, days):
    first = output_hashes(run(days[3]))
    second = output_hashes(run(days[3]))
    assert set(first) == set(ASSET_KEYS)
    assert first == second


def test_a_three_day_backfill_succeeds(run, lab, days):
    hashes = {}
    for day in days[:3]:
        result = run(day)
        assert result.success, day
        hashes[day] = output_hashes(result)
    lake = Path(lab.lake_root)
    assert sorted(p.name for p in (lake / "bronze").iterdir()) == [
        f"event_date={d}" for d in days[:3]
    ]
    assert len({h["bronze_events"] for h in hashes.values()}) == 3  # each day its own data
    for day in days[:3]:
        assert (lake / "ml" / day / "queue.json").exists()


def test_backfill_order_does_not_change_ingested_partitions(defs, lab, run, days, tmp_path):
    import dagster as dg

    in_order = {d: output_hashes(run(d))["bronze_events"] for d in days[:2]}
    other = lab.model_copy(update={"lake_root": str(tmp_path / "lake2")})
    instance = dg.DagsterInstance.ephemeral()
    reversed_order = {}
    for d in reversed(days[:2]):
        r = dg.materialize(defs, partition_key=d, resources={"lab": other}, instance=instance)
        reversed_order[d] = output_hashes(r)["bronze_events"]
    assert reversed_order == in_order
