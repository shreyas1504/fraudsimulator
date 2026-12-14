"""What the attacker may change, and how a change maps onto the model's features."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from fraudlab.redteam.constraints import apply_params, check_params

HISTORY = [
    "card_seen_before",
    "new_country_for_card",
    "new_device_for_card",
    "new_ip_for_card",
    "card_tx_count_1h",
    "card_tx_count_24h",
    "card_distinct_devices_24h",
    "has_card_history",
]

_spec = importlib.util.spec_from_file_location("m6_toy", Path(__file__).with_name("_toy.py"))
toy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(toy)


def test_layout_finds_every_column_and_the_categories(layout):
    assert layout.categories == toy.CATS
    assert layout.col["log_amount"] == 0
    assert set(HISTORY) <= set(layout.col)
    x = toy.make_rows(1, 0)[0]
    assert layout.category_of(x) in toy.CATS


def test_identity_params_return_the_original_row(layout):
    x = toy.make_rows(1, 1)[0]
    rows = apply_params(layout, x, f=1.0, h=0.0, mcc=layout.category_of(x), k=1)
    assert rows.shape == (1, len(toy.NAMES))
    assert np.allclose(rows[0], x)


def test_amount_scales_log_amount_and_the_median_ratio(layout):
    x = toy.make_rows(5, 2)[3]
    amount = np.expm1(x[0])
    rows = apply_params(layout, x, f=0.8, h=0.0, mcc=layout.category_of(x), k=2)
    assert np.allclose(np.expm1(rows[:, 0]), amount * 0.8 / 2)
    if x[layout.col["has_card_history"]] == 1:
        assert np.allclose(rows[0, 12], x[12] * 0.4)


def test_hour_shift_rotates_the_time_of_day(layout):
    x = toy.make_rows(1, 3)[0]
    rows = apply_params(layout, x, f=1.0, h=6.0, mcc=layout.category_of(x), k=1)
    a0 = np.arctan2(x[3], x[4])
    a1 = np.arctan2(rows[0, 3], rows[0, 4])
    assert np.isclose(np.mod(a1 - a0, 2 * np.pi), 2 * np.pi * 6 / 24)


def test_category_change_moves_the_one_hot_only(layout):
    x = toy.make_rows(1, 4)[0]
    orig = layout.category_of(x)
    to = next(c for c in toy.CATS if c != orig)
    rows = apply_params(layout, x, f=1.0, h=0.0, mcc=to, k=1)
    assert layout.category_of(rows[0]) == to
    assert rows[0, 14:].sum() == 1.0
    assert np.allclose(rows[0, :14], x[:14])


def test_split_parts_update_velocity_and_first_seen_flags_like_a_feature_store(layout):
    x = toy.make_rows(1, 5)[0]
    x[layout.col["card_seen_before"]] = 0
    x[layout.col["new_device_for_card"]] = 1
    x[layout.col["has_card_history"]] = 0
    x[layout.col["amount_vs_card_median_30d"]] = 1.0
    rows = apply_params(layout, x, f=1.0, h=0.0, mcc=layout.category_of(x), k=3)
    c = layout.col
    assert list(rows[:, c["card_tx_count_1h"]]) == [x[c["card_tx_count_1h"]] + j for j in range(3)]
    assert list(rows[:, c["card_tx_count_24h"]]) == [
        x[c["card_tx_count_24h"]] + j for j in range(3)
    ]
    assert list(rows[:, c["card_seen_before"]]) == [0, 1, 1]
    assert list(rows[:, c["new_device_for_card"]]) == [1, 0, 0]
    assert list(rows[:, c["has_card_history"]]) == [0, 1, 1]
    assert np.allclose(rows[:, c["amount_vs_card_median_30d"]], 1.0)  # equal parts
    assert np.allclose(rows[:, c["card_distinct_devices_24h"]], x[c["card_distinct_devices_24h"]])


@pytest.mark.parametrize(
    ("f", "h", "to", "k", "ok"),
    [
        (1.0, 0.0, "5411", 1, True),
        (0.8, -6.0, "5812", 3, True),
        (1.2, 6.0, "5541", 2, True),
        (0.79, 0.0, "5411", 1, False),
        (1.0, 6.01, "5411", 1, False),
        (1.0, 0.0, "6051", 1, False),  # not a neighbour of grocery
        (1.0, 0.0, "5411", 4, False),
        (1.0, 0.0, "5411", 0, False),
    ],
)
def test_check_params(cons, f, h, to, k, ok):
    assert check_params(cons, "5411", f, h, to, k) is ok
