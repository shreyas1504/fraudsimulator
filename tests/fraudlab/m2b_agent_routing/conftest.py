"""Card events (M2 simulator) and agent sessions (X1 simulator) through one lake."""

from __future__ import annotations

import pytest

from fraudlab.data.simulator import load_config, simulate

SMALL = {"days": 2, "entities": {"n_customers": 200, "n_merchants": 60}}
ATTACK_TYPES = (
    "prompt_injection",
    "mandate_tampering",
    "replay",
    "hijacked_credentials",
    "scope_creep_split",
    "typosquat_merchant",
    "runaway_retry",
)


@pytest.fixture(scope="session")
def attack_types():
    return ATTACK_TYPES


@pytest.fixture(scope="session")
def card_cfg():
    return load_config(overrides=SMALL)


@pytest.fixture(scope="session")
def card_events(card_cfg):
    return simulate(card_cfg, seed=5).events


@pytest.fixture(scope="session")
def agent_events(card_cfg):
    from pipeline.agents import agent_events

    start = float(card_cfg["start_ts"])
    return agent_events(
        seed=9, n_sessions=60, start_ts=start, end_ts=start + 2 * 86400, each_attack=3
    )


@pytest.fixture(scope="session")
def lake(tmp_path_factory, card_events, agent_events):
    from pipeline.lakehouse import build_lake, write_bronze

    root = tmp_path_factory.mktemp("mixed")
    mixed = sorted(card_events + agent_events, key=lambda e: (e["event_ts"], e["event_id"]))
    write_bronze(mixed, root, seed=4)
    return {"root": root, "report": build_lake(root)}


@pytest.fixture
def con(lake):
    from pipeline.lakehouse import connect

    c = connect(lake["root"])
    yield c
    c.close()
