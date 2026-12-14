"""Acceptance 1: seeded runs are identical."""

from __future__ import annotations

import copy

from fraudlab.data.simulator import events_hash, simulate


def test_same_seed_gives_identical_events(cfg, sim):
    again = simulate(cfg, seed=42)
    assert again.events == sim.events
    assert events_hash(again.events) == events_hash(sim.events)


def test_different_seed_gives_different_events(cfg, sim):
    assert events_hash(simulate(cfg, seed=43).events) != events_hash(sim.events)


def test_scenarios_use_independent_streams(cfg, sim):
    # Changing one attack's config must not move a single benign event.
    other = copy.deepcopy(cfg)
    other["attacks"]["card_testing"]["campaigns"] += 5
    benign = [e for e in sim.events if not e["ground_truth"]["is_fraud"]]
    benign2 = [e for e in simulate(other, seed=42).events if not e["ground_truth"]["is_fraud"]]
    strip = [{k: v for k, v in e.items() if k != "event_id"} for e in benign]
    strip2 = [{k: v for k, v in e.items() if k != "event_id"} for e in benign2]
    assert strip == strip2


def test_events_are_time_ordered_with_unique_ids(sim):
    ts = [e["event_ts"] for e in sim.events]
    assert ts == sorted(ts)
    assert len({e["event_id"] for e in sim.events}) == len(sim.events)


def test_short_periods_work_and_stay_inside_the_period():
    from fraudlab.data.simulator import load_config

    cfg = load_config(overrides={"days": 1, "entities": {"n_customers": 150}})
    events = simulate(cfg, seed=3).events
    end = cfg["start_ts"] + cfg["days"] * 86400
    assert events and all(cfg["start_ts"] <= e["event_ts"] < end for e in events)
