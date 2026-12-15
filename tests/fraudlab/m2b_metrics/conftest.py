"""A small in-memory benchmark run (same code path as the Docker run, sequential, no pacing)."""

from __future__ import annotations

import pytest

SMALL = {
    "n_events": 4000,
    "agent_sessions": 300,
    "simulator": {"days": 2, "entities": {"n_customers": 300, "n_merchants": 80}},
    "baseline_events": 500,
}


@pytest.fixture(scope="session")
def small_cfg():
    from pipeline.bench import load_config

    return load_config(overrides=SMALL)


@pytest.fixture(scope="session")
def small_run(small_cfg, tmp_path_factory):
    from pipeline.bench import run_bench

    return run_bench(small_cfg, seed=42, backend="memory", workdir=tmp_path_factory.mktemp("b1"))
