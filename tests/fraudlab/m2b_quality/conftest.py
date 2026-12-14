"""Small simulated event sets for the contract and quality-check tests."""

from __future__ import annotations

import pytest

from fraudlab.data.simulator import load_config, simulate

SMALL = {"days": 2, "entities": {"n_customers": 200, "n_merchants": 60}}


@pytest.fixture(scope="session")
def sim():
    return simulate(load_config(overrides=SMALL), seed=21)


@pytest.fixture(scope="session")
def events(sim):
    return sim.events


@pytest.fixture(scope="session")
def lake(tmp_path_factory, events):
    from pipeline.lakehouse import build_lake, write_bronze

    root = tmp_path_factory.mktemp("qlake")
    write_bronze(events, root, seed=3)
    return {"root": root, "report": build_lake(root)}
