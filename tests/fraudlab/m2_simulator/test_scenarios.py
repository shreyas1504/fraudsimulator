"""Acceptance 3: every attack type appears with its scenario tag, with its signature."""

from __future__ import annotations

from fraudlab.data.simulator import SCENARIOS, to_frame


def test_every_scenario_appears_with_its_tag(sim):
    df = to_frame(sim.events)
    assert set(SCENARIOS) == {
        "card_testing",
        "account_takeover",
        "device_ring",
        "merchant_collusion",
    }
    assert set(df["scenario"]) == {"benign", *SCENARIOS}
    assert (df.loc[df["scenario"] == "benign", "is_fraud"] == False).all()  # noqa: E712
    assert df.loc[df["scenario"] != "benign", "is_fraud"].all()


def test_card_testing_is_a_burst_of_tiny_amounts(cfg, sim):
    df = to_frame(sim.events)
    ct = df[df["scenario"] == "card_testing"]
    c = cfg["attacks"]["card_testing"]
    small = ct["amount_cents"] <= c["probe_max_cents"]
    assert small.mean() >= 0.8
    spans = ct[small].groupby("card_id")["event_ts"].agg(lambda t: t.max() - t.min())
    assert (spans <= c["burst_minutes"] * 60).all()


def test_account_takeover_uses_a_new_device_and_foreign_geo(sim):
    df = to_frame(sim.events)
    known = sim.entities.customer_devices
    ato = df[df["scenario"] == "account_takeover"]
    assert len(ato) > 0
    for row in ato.itertuples():
        assert row.device_id not in known[row.customer_id]
        assert row.country != sim.entities.customers.loc[row.customer_id, "country"]


def test_device_ring_shares_devices_across_many_cards(cfg, sim):
    df = to_frame(sim.events)
    ring = df[df["scenario"] == "device_ring"]
    cards_per_device = ring.groupby("device_id")["card_id"].nunique()
    assert cards_per_device.max() >= cfg["attacks"]["device_ring"]["cards_min"]
    benign = df[df["scenario"] == "benign"]
    assert (
        benign.groupby("device_id")["customer_id"]
        .nunique()
        .loc[lambda s: s.index.str.startswith("dev-")]
        .max()
        <= 1
    )


def test_merchant_collusion_targets_colluding_merchants_with_refunds(sim):
    df = to_frame(sim.events)
    col = df[df["scenario"] == "merchant_collusion"]
    colluders = set(sim.entities.merchants.index[sim.entities.merchants["colluding"]])
    assert colluders and set(col["merchant_id"]) <= colluders
    assert (col["channel"] == "refund").any()
