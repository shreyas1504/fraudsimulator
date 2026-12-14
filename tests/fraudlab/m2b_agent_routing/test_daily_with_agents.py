"""The daily Dagster pipeline carries agent sessions too."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

SMALL = {"days": 2, "entities": {"n_customers": 150, "n_merchants": 50}}


def test_a_daily_partition_includes_agent_events(tmp_path):
    import dagster as dg

    from pipeline.orchestration import LabResource, build_assets

    lab = LabResource(
        lake_root=str(tmp_path / "lake"), seed=3, sim_overrides=json.dumps(SMALL), agent_sessions=40
    )
    r = dg.materialize(
        build_assets("2026-01-01", "2026-01-03"),
        partition_key="2026-01-01",
        resources={"lab": lab},
        instance=dg.DagsterInstance.ephemeral(),
    )
    assert r.success
    scores = pd.read_parquet(Path(lab.lake_root) / "ml" / "2026-01-01" / "scores.parquet")
    assert set(scores["source"]) == {"card", "agent"}
