"""The orchestration runs from its CLI (a backfill over a date range) and exposes Definitions."""

from __future__ import annotations

import json


def test_cli_backfills_a_range(tmp_path, capsys):
    from pipeline.orchestration import main

    from .conftest import SMALL

    rc = main(
        [
            "--lake", str(tmp_path / "lake"),
            "--from", "2026-01-01",
            "--to", "2026-01-02",
            "--sim", json.dumps({**SMALL, "days": 2}),
        ]
    )  # fmt: skip
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert [p["partition"] for p in out] == ["2026-01-01", "2026-01-02"]
    assert all(p["success"] for p in out)


def test_definitions_load_for_dagster_dev():
    from pipeline.definitions import defs

    graph = defs.resolve_asset_graph()
    keys = {k.to_user_string() for k in graph.get_all_asset_keys()}
    assert {
        "bronze_events",
        "lake_tables",
        "fraud_model",
        "scores",
        "decisions",
        "queue_sim",
    } <= keys
