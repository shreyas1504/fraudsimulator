"""Acceptance 2 and 4: fraud rate, amounts, per-scenario counts and customer behavior."""

from __future__ import annotations

import numpy as np

from fraudlab.data.simulator import SCENARIOS, expected_scenario_events, to_frame


def test_fraud_rate_within_configured_tolerance(cfg, sim):
    df = to_frame(sim.events)
    lo, hi = cfg["tolerances"]["fraud_rate"]
    assert lo <= df["is_fraud"].mean() <= hi


def test_per_scenario_counts_within_tolerance(cfg, sim):
    df = to_frame(sim.events)
    rel = cfg["tolerances"]["scenario_count_rel"]
    expected = expected_scenario_events(cfg)
    for scenario in SCENARIOS:
        got = int((df["scenario"] == scenario).sum())
        assert abs(got - expected[scenario]) <= rel * expected[scenario], (scenario, got)


def test_benign_arrival_rate_matches_config(cfg, sim):
    df = to_frame(sim.events)
    beh = cfg["behavior"]
    expected = beh["rate_shape"] * beh["rate_scale"]  # mean of the gamma daily rate
    n_cust = cfg["entities"]["n_customers"]
    got = (df["scenario"] == "benign").sum() / (n_cust * cfg["days"])
    assert abs(got - expected) <= cfg["tolerances"]["arrival_rate_rel"] * expected


def test_benign_amount_distribution_matches_config_per_category(cfg, sim):
    df = to_frame(sim.events)
    benign = df[df["scenario"] == "benign"]
    tol = cfg["tolerances"]["log_amount_abs"]
    spread = cfg["behavior"]["customer_spend_sigma"]
    for mcc, cat in cfg["merchant_categories"].items():
        if cat.get("refund_only"):
            continue
        logs = np.log(benign.loc[benign["merchant_category"] == mcc, "amount_cents"] / 100.0)
        assert len(logs) > 100, mcc
        assert abs(np.median(logs) - cat["amount_mu"]) <= tol, mcc
        assert abs(logs.std() - np.hypot(cat["amount_sigma"], spread)) <= tol, mcc


def test_customers_transact_mostly_in_their_active_hours(cfg, sim):
    df = sim.frame()  # adds entity columns such as the customer's peak hour
    benign = df[df["scenario"] == "benign"]
    within = (
        benign["hour_offset_from_peak"].abs() <= 2 * cfg["behavior"]["active_hours_sd"]
    ).mean()
    assert within >= 0.9


def test_shipped_default_config_meets_its_own_tolerances():
    from fraudlab.data.simulator import load_config, simulate

    cfg = load_config()
    df = to_frame(simulate(cfg, seed=cfg["seed"]).events)
    lo, hi = cfg["tolerances"]["fraud_rate"]
    assert lo <= df["is_fraud"].mean() <= hi
    rel = cfg["tolerances"]["scenario_count_rel"]
    for scenario, expected in expected_scenario_events(cfg).items():
        assert abs((df["scenario"] == scenario).sum() - expected) <= rel * expected, scenario
