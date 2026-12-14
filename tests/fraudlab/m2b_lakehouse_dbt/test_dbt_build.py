"""Acceptance 1: every dbt test passes (unique, not_null, accepted_values, custom range); lineage."""

from __future__ import annotations

import json


def test_dbt_build_succeeds_with_all_tests_passing(lake):
    rep = lake["report"]
    assert rep.dbt_failed == [], rep.dbt_failed
    tests = [r for r in rep.dbt_results if r["resource_type"] == "test"]
    assert len(tests) >= 15
    names = " ".join(r["unique_id"] for r in tests)
    for kind in (
        "unique_",
        "not_null_",
        "accepted_values_",
        "in_range_",
        "assert_no_label_before_delay",
    ):
        assert kind in names, kind
    assert all(r["status"] == "pass" for r in tests)


def test_lineage_runs_bronze_to_silver_to_gold(lake):
    target = lake["root"] / "dbt" / "target"
    manifest = json.loads((target / "manifest.json").read_text())
    parents = manifest["parent_map"]
    model = "model.fraudlab_lake."
    assert model + "stg_bronze_events" in parents[model + "silver_events_all"]
    assert model + "silver_events_all" in parents[model + "silver_events"]
    assert model + "silver_events" in parents[model + "gold_features"]
    assert {model + "gold_features", model + "gold_labels"} <= set(
        parents[model + "gold_model_inputs"]
    )
    assert (target / "catalog.json").exists()  # dbt docs generate ran
