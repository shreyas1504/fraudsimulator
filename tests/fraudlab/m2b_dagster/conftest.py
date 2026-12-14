"""A four-day simulated period, materialized partition by partition on an ephemeral instance."""

from __future__ import annotations

import json

import pytest

SMALL = {
    "days": 4,
    "entities": {"n_customers": 250, "n_merchants": 60},
    "attacks": {
        "card_testing": {"campaigns": 6},
        "account_takeover": {"incidents": 6},
        "device_ring": {"rings": 1},
        "merchant_collusion": {"merchants": 1},
    },
}
DAYS = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]


@pytest.fixture
def make_lab(tmp_path):
    """A fresh LabResource (Dagster rebuilds resources from their init config, so model_copy
    updates would not reach the assets)."""
    from pipeline.orchestration import LabResource

    def _make(**overrides):
        base = {"lake_root": str(tmp_path / "lake"), "seed": 11, "sim_overrides": json.dumps(SMALL)}
        return LabResource(**{**base, **overrides})

    return _make


@pytest.fixture
def lab(make_lab):
    return make_lab()


@pytest.fixture(scope="module")
def defs():
    from pipeline.orchestration import build_assets

    return build_assets(start_date=DAYS[0], end_date="2026-01-05")


@pytest.fixture
def run(defs, lab):
    import dagster as dg

    instance = dg.DagsterInstance.ephemeral()

    def _run(day, lab_resource=None, raise_on_error=True):
        return dg.materialize(
            defs,
            partition_key=day,
            resources={"lab": lab_resource or lab},
            instance=instance,
            raise_on_error=raise_on_error,
        )

    return _run


@pytest.fixture
def days():
    return DAYS


@pytest.fixture
def small():
    return SMALL


@pytest.fixture
def materialized():
    def _keys(result):
        return {
            e.event_specific_data.materialization.asset_key.to_user_string()
            for e in result.get_asset_materialization_events()
        }

    return _keys
