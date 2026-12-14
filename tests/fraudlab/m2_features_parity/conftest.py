"""Hand-built mini sequences (in ARRIVAL order) with their expected feature values."""

from __future__ import annotations

import pytest


def ev(event_id, ts, card="c1", device="dA", amount=100):
    return {
        "event_id": event_id,
        "event_ts": float(ts),
        "card_id": card,
        "device_id": device,
        "amount_cents": amount,
    }


HOUR, DAY = 3600.0, 86400.0

CASES = {
    # e at exactly t-1h is outside the 1h window; 0.5 s inside is in.
    "boundary": (
        [ev("a", 0), ev("c", HOUR - 0.5), ev("b", HOUR)],
        {
            "a": {"card_tx_count_1h": 1, "card_tx_count_24h": 1},
            "c": {"card_tx_count_1h": 2, "card_tx_count_24h": 2},
            "b": {"card_tx_count_1h": 2, "card_tx_count_24h": 3},
        },
    ),
    # Equal timestamps never count each other, whatever the arrival order.
    "ties": (
        [ev("x", 100, device="d1"), ev("y", 100, device="d2"), ev("z", 101, device="d3")],
        {
            "x": {"card_tx_count_1h": 1, "card_distinct_devices_24h": 1},
            "y": {"card_tx_count_1h": 1, "card_distinct_devices_24h": 1},
            "z": {"card_tx_count_1h": 3, "card_distinct_devices_24h": 3},
        },
    ),
    # r is late (arrives after q) but within the allowed lateness: it sees p; q never sees r.
    "late": (
        [ev("p", 0), ev("q", 1000), ev("r", 500)],
        {
            "p": {"card_tx_count_1h": 1},
            "q": {"card_tx_count_1h": 2},
            "r": {"card_tx_count_1h": 2},
        },
    ),
    # s is later than the allowed lateness (6 h behind the watermark): dropped, and invisible to t.
    "too_late": (
        [ev("p", 0), ev("q", 30000), ev("s", 1000), ev("t", 31000)],
        {
            "p": {"card_tx_count_24h": 1},
            "q": {"card_tx_count_24h": 2},
            "s": None,
            "t": {"card_tx_count_24h": 3},
        },
    ),
    # Amount vs the card's 30-day median of earlier payments (None without history).
    "median": (
        [
            ev("m1", 0, amount=100),
            ev("m2", 10, amount=300),
            ev("m3", 20, amount=200),
            ev("m4", 30, amount=50),
        ],
        {
            "m1": {"amount_vs_card_median_30d": None},
            "m2": {"amount_vs_card_median_30d": 3.0},
            "m3": {"amount_vs_card_median_30d": 1.0},
            "m4": {"amount_vs_card_median_30d": 0.25},
        },
    ),
    # Distinct devices count the event's own device; devices older than 24 h drop out.
    "devices": (
        [
            ev("d0", 0, device="old"),
            ev("d1", DAY + 10, device="A"),
            ev("d2", DAY + 20, device="B"),
            ev("d3", DAY + 30, device="A"),
        ],
        {
            "d1": {"card_distinct_devices_24h": 1, "card_tx_count_24h": 1},
            "d2": {"card_distinct_devices_24h": 2},
            "d3": {"card_distinct_devices_24h": 2, "card_tx_count_24h": 3},
        },
    ),
    # Another card at the same times never leaks into c1's features; 30-day window edge.
    "cards_and_30d": (
        [
            ev("k1", 0, card="c2", amount=999),
            ev("k2", 5, amount=100),
            ev("k3", 30 * DAY + 5, amount=100),
            ev("k4", 30 * DAY + 6, amount=400),
        ],
        {
            "k1": {"card_tx_count_1h": 1},
            "k2": {"card_tx_count_1h": 1, "amount_vs_card_median_30d": None},
            "k3": {"amount_vs_card_median_30d": None, "card_tx_count_24h": 1},
            "k4": {"amount_vs_card_median_30d": 4.0},
        },
    ),
}


def check(got, expected):
    for event_id, exp in expected.items():
        if exp is None:
            assert got[event_id] is None, event_id
            continue
        assert got[event_id] is not None, event_id
        for name, value in exp.items():
            assert got[event_id][name] == value, (event_id, name, got[event_id][name], value)


@pytest.fixture(params=sorted(CASES))
def case(request):
    events, expected = CASES[request.param]
    return request.param, events, expected


@pytest.fixture
def checker():
    return check


@pytest.fixture
def make_event():
    return ev
