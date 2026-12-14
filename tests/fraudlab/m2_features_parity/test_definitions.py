"""Acceptance 1: hand-built sequences pin window boundaries, ties and late events (spec as code)."""

from __future__ import annotations

from fraudlab.features.definitions import (
    ALLOWED_LATENESS_SECONDS,
    FEATURE_NAMES,
    RETENTION_SECONDS,
    reference_features,
)


def test_reference_matches_hand_built_cases(case, checker):
    _, events, expected = case
    checker(reference_features(events), expected)


def test_definitions_are_pinned():
    assert FEATURE_NAMES == (
        "card_tx_count_1h",
        "card_tx_count_24h",
        "card_distinct_devices_24h",
        "amount_vs_card_median_30d",
    )
    assert ALLOWED_LATENESS_SECONDS == 6 * 3600
    assert RETENTION_SECONDS >= 30 * 86400 + ALLOWED_LATENESS_SECONDS


def test_duplicate_event_ids_are_rejected(make_event):
    import pytest

    with pytest.raises(ValueError):
        reference_features([make_event("a", 0), make_event("a", 1)])
