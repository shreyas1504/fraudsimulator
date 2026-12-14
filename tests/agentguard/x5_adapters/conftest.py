from __future__ import annotations

import pytest

from agentguard.adapters import ADAPTERS
from agentguard.sim import Simulator, load_config


@pytest.fixture(scope="session")
def sim():
    return Simulator(load_config(), seed=21)


@pytest.fixture(scope="session")
def benign(sim):
    """Benign sessions with at least one cart (each yields a signed intent + cart pair)."""
    return [s for s in sim.generate(60, benign_only=True) if s.submissions]


@pytest.fixture(params=sorted(ADAPTERS), ids=sorted(ADAPTERS))
def adapter(request):
    return ADAPTERS[request.param]
