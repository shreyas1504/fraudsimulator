"""Build one small lake (bronze via the streaming code, then dbt silver and gold) per session."""

from __future__ import annotations

import pytest

from fraudlab.data.simulator import load_config, simulate
from streaming.producer import FaultConfig

SMALL = {
    "days": 3,
    "entities": {"n_customers": 400, "n_merchants": 100},
    "attacks": {
        "card_testing": {"campaigns": 4},
        "account_takeover": {"incidents": 4},
        "device_ring": {"rings": 1},
        "merchant_collusion": {"merchants": 1},
    },
}
FAULTS = FaultConfig(duplicate_rate=0.01, late_rate=0.03, malformed_rate=0.005)


@pytest.fixture(scope="session")
def sim_cfg():
    return load_config(overrides=SMALL)


@pytest.fixture(scope="session")
def events(sim_cfg):
    return simulate(sim_cfg, seed=13).events


@pytest.fixture(scope="session")
def too_late_event(events, sim_cfg):
    # Same card (so the same partition) as the last event, but stamped at the very start of the
    # period and sent last: far beyond the allowed lateness behind its partition's watermark.
    e = dict(events[-1])
    e["event_id"] = "evt-too-late-0001"
    e["event_ts"] = float(sim_cfg["start_ts"]) + 60.0
    return e


@pytest.fixture(scope="session")
def lake(tmp_path_factory, events, too_late_event, sim_cfg):
    from pipeline.lakehouse import build_lake, write_bronze

    root = tmp_path_factory.mktemp("lake")
    produced = write_bronze(events, root, seed=5, faults=FAULTS, extra_events=[too_late_event])
    # As of ten days after the period: some fraud chargebacks have arrived, others are pending.
    as_of = float(sim_cfg["start_ts"]) + (int(sim_cfg["days"]) + 10) * 86400
    report = build_lake(root, label_as_of_ts=as_of, docs=True)
    return {"root": root, "produced": produced, "report": report, "as_of": as_of}


@pytest.fixture
def con(lake):
    from pipeline.lakehouse import connect

    c = connect(lake["root"])
    yield c
    c.close()
