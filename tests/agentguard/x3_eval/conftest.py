from __future__ import annotations

import copy

import pytest

from agentguard.bench.generate import build, load_eval_config


@pytest.fixture(scope="session")
def eval_cfg():
    return load_eval_config()


@pytest.fixture(scope="session")
def small_cfg(eval_cfg):
    """The real config with small splits: the same code path, seconds instead of minutes."""
    cfg = copy.deepcopy(eval_cfg)
    for name, n in (("dev", 300), ("cal", 200), ("eval", 200)):
        cfg["splits"][name]["benign"] = n
        cfg["splits"][name]["attacks_per_type"] = 20
    return cfg


@pytest.fixture(scope="session")
def small_splits(small_cfg):
    return build(small_cfg)
