"""The lakehouse runs end to end from its CLI (in-memory broker, no Docker)."""

from __future__ import annotations

import json


def test_cli_builds_bronze_silver_gold(tmp_path, capsys):
    from pipeline.lakehouse import main

    rc = main(
        [
            "--memory",
            "--lake",
            str(tmp_path),
            "--set",
            "days=1",
            "--set",
            "entities.n_customers=150",
        ]
    )
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["dbt_failed"] == [] and summary["silver_rows"] > 0
    assert any((tmp_path / "bronze").rglob("*.parquet"))
    assert any((tmp_path / "silver").rglob("*.parquet"))
    assert (tmp_path / "gold" / "features.parquet").exists()
