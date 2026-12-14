"""Acceptance 3: Hypothesis properties: counts never negative; tie order never matters."""

from __future__ import annotations

import fakeredis
from fraudlab.features.definitions import FEATURE_NAMES, reference_features
from fraudlab.features.offline_duckdb import offline_features
from fraudlab.features.online_redis import OnlineFeatureStore
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

# Few distinct timestamps on purpose, so ties and late arrivals are common.
EVENT = st.tuples(
    st.sampled_from([0.0, 10.0, 3600.0, 3610.0, 50000.0, 86400.0, 90000.0]),
    st.sampled_from(["c1", "c2"]),
    st.sampled_from(["d1", "d2", "d3"]),
    st.integers(min_value=1, max_value=10_000),
)


def build(rows):
    return [
        {"event_id": f"e{i}", "event_ts": ts, "card_id": c, "device_id": d, "amount_cents": a}
        for i, (ts, c, d, a) in enumerate(rows)
    ]


def tie_shuffle(events, keys):
    """Reorder events that share a timestamp, keeping every other relative order."""
    out = list(events)
    by_ts = {}
    for pos, e in enumerate(out):
        by_ts.setdefault(e["event_ts"], []).append(pos)
    for positions in by_ts.values():
        group = sorted((out[p] for p in positions), key=lambda g: keys[int(g["event_id"][1:])])
        for p, g in zip(positions, group, strict=True):
            out[p] = g
    return out


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(EVENT, min_size=1, max_size=25))
def test_counts_are_never_negative(rows):
    events = build(rows)
    for impl in (reference_features, offline_features):
        for f in impl(events).values():
            if f is None:
                continue
            assert f["card_tx_count_1h"] >= 1
            assert f["card_tx_count_24h"] >= f["card_tx_count_1h"]
            assert f["card_distinct_devices_24h"] >= 1
            r = f["amount_vs_card_median_30d"]
            assert r is None or r > 0


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.lists(EVENT, min_size=1, max_size=25),
    st.lists(st.integers(0, 1000), min_size=25, max_size=25),
)
def test_features_are_invariant_to_the_order_of_equal_timestamps(rows, keys):
    events = build(rows)
    shuffled = tie_shuffle(events, keys)
    ref = reference_features(events)
    assert reference_features(shuffled) == ref
    assert offline_features(shuffled) == ref
    assert OnlineFeatureStore(fakeredis.FakeRedis()).replay(shuffled) == ref
    assert set(next(v for v in ref.values() if v is not None)) == set(FEATURE_NAMES)
