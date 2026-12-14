from __future__ import annotations

import pytest

from agentguard.sim import Simulator, load_config


@pytest.fixture(scope="session")
def config():
    return load_config()


@pytest.fixture(scope="session")
def mixed_sim(config):
    sim = Simulator(config, seed=7)
    sim.sessions_ = sim.generate(3000)
    return sim


@pytest.fixture(scope="session")
def mixed_sessions(mixed_sim):
    """A mixed stream large enough that every attack type and variant appears."""
    return mixed_sim.sessions_


@pytest.fixture(scope="session")
def sim(config):
    return Simulator(config, seed=11)
