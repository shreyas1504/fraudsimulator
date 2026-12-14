"""A hand-made facts packet for the m6-memos tests."""

from __future__ import annotations

import pytest

from fraudlab.explain.packet import Factor, FactsPacket


@pytest.fixture
def packet() -> FactsPacket:
    return FactsPacket(
        transaction_id="evt-000123",
        model="xgboost",
        score=0.8731,
        threshold=0.0251,
        amount=1249.5,
        action="review",
        factors=[
            Factor("amount_vs_card_median_30d", "amount vs card 30-day median", 6.2, 1.8342),
            Factor("new_device_for_card", "new device for card", 1.0, 0.9121),
            Factor("mcc_6051", "merchant category 6051 (gift cards/crypto)", 1.0, 0.4410),
            Factor("card_tx_count_1h", "card transactions in the last hour", 3.0, 0.2205),
            Factor("hour_cos", "hour of day (cosine)", 0.866, -0.1302),
        ],
    )
