"""Acceptance 2: replay the full simulator stream through Redis and compare with DuckDB."""

from __future__ import annotations

import itertools

import fakeredis
import pytest

from fraudlab.data.simulator import load_config, simulate
from fraudlab.features.offline_duckdb import offline_features
from fraudlab.features.online_redis import OnlineFeatureStore
from fraudlab.features.parity import compare
from fraudlab.features.replay import arrival_order


@pytest.fixture(scope="module")
def stream():
    cfg = load_config()  # the full default simulator config
    events = simulate(cfg, seed=42).events
    return arrival_order(events, seed=42, late_fraction=0.02, too_late_fraction=0.001)


@pytest.fixture(scope="module")
def offline(stream):
    return offline_features(stream)


def test_full_simulator_stream_has_zero_mismatches(stream, offline):
    online = OnlineFeatureStore(fakeredis.FakeRedis()).replay(stream)
    report = compare(offline, online)
    assert report.n_events == len(stream)
    assert report.n_compared > 0.99 * len(stream)
    assert report.too_late_offline == report.too_late_online > 0
    assert report.mismatches == 0, report.examples[:5]


def test_parity_check_has_teeth(stream, offline):
    # An online store that forgets to drop too-late events must be caught.
    online = OnlineFeatureStore(fakeredis.FakeRedis(), _bug_accept_too_late=True).replay(
        stream[:20000]
    )
    sub = {k: offline[k] for k in online}
    assert compare(sub, online).mismatches > 0


def test_arrival_order_injects_late_events_deterministically():
    events = [{"event_id": str(i), "event_ts": float(i * 60)} for i in range(5000)]
    a = arrival_order(events, seed=1, late_fraction=0.05, too_late_fraction=0.01)
    b = arrival_order(events, seed=1, late_fraction=0.05, too_late_fraction=0.01)
    assert [e["event_id"] for e in a] == [e["event_id"] for e in b]
    out_of_order = sum(1 for x, y in itertools.pairwise(a) if y["event_ts"] < x["event_ts"])
    assert out_of_order > 0
    assert sorted(e["event_id"] for e in a) == sorted(e["event_id"] for e in events)
