"""An operator reruns the streaming job into the same bronze after an interrupted run: bronze files
are named by offset range, so the rerun overwrites instead of adding copies, and silver is unchanged."""

from __future__ import annotations

import json


def _demo(bronze, capsys):
    from streaming.__main__ import main

    rc = main(
        ["demo", "--memory", "--bronze", str(bronze), "--seed", "5",
         "--set", "days=1", "--set", "entities.n_customers=120"]
    )  # fmt: skip
    assert rc == 0
    return json.loads(capsys.readouterr().out)


def test_rerunning_the_job_into_the_same_bronze_changes_nothing(tmp_path, capsys, silver_of):
    first = _demo(tmp_path / "bronze", capsys)
    files_first = sorted(p.name for p in (tmp_path / "bronze").rglob("*.parquet"))
    _, _, h1 = silver_of(tmp_path)

    second = _demo(tmp_path / "bronze", capsys)
    files_second = sorted(p.name for p in (tmp_path / "bronze").rglob("*.parquet"))
    report, df2, h2 = silver_of(tmp_path)

    assert first["bronze"]["written"] == second["bronze"]["written"] > 0
    assert files_second == files_first  # same offset ranges, same names: overwritten, not added
    assert report.duplicates_removed == first["produced"]["duplicates"]
    assert h2 == h1 and len(df2) == df2["event_id"].nunique()
    assert second["features"]["processed"] == first["features"]["processed"]
