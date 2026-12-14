"""Agent traffic through the public entry points: the lakehouse CLI, the backfill CLI, Dagster."""

from __future__ import annotations

import json

import duckdb


def test_lakehouse_cli_mixes_agent_sessions(tmp_path, capsys):
    from pipeline.lakehouse import main

    rc = main(
        [
            "--memory", "--lake", str(tmp_path),
            "--set", "days=1", "--set", "entities.n_customers=120",
            "--agents", "40",
        ]
    )  # fmt: skip
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["dbt_failed"] == [] and summary["checks_failed"] == []
    sources = dict(
        duckdb.sql(
            f"select source, count(*) from read_parquet('{tmp_path.as_posix()}/gold/labels.parquet') "
            "group by 1"
        ).fetchall()
    )
    assert sources["card"] > 0 and sources["agent"] > 0


def test_backfill_cli_mixes_agent_sessions(tmp_path, capsys):
    from pipeline.orchestration import main

    sim = {"days": 2, "entities": {"n_customers": 120, "n_merchants": 40}}
    rc = main(
        [
            "--lake", str(tmp_path / "lake"),
            "--from", "2026-01-01", "--to", "2026-01-02",
            "--sim", json.dumps(sim), "--agents", "40",
        ]
    )  # fmt: skip
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert [p["partition"] for p in out] == ["2026-01-01", "2026-01-02"]
    assert all(p["success"] and len(p["hashes"]) == 6 for p in out)


def test_dagster_definitions_expose_the_agent_setting():
    from pipeline.definitions import defs
    from pipeline.orchestration import LabResource

    assert "agent_sessions" in LabResource.model_fields
    keys = {k.to_user_string() for k in defs.resolve_asset_graph().get_all_asset_keys()}
    assert "bronze_events" in keys
