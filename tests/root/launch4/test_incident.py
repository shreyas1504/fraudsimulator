"""The simulated incident: drift monitor, the bug, a small replay through /score, the committed result."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import numpy as np
import pytest

from api import incident
from api.monitor import DriftMonitor
from contracts.results import config_hash, results_hash
from contracts.validate import validate

ROOT = Path(__file__).resolve().parents[3]
RESULT = ROOT / "results" / "serving" / "m7_incident.json"


def test_psi_is_near_zero_on_the_reference_and_large_after_a_shift():
    rng = np.random.default_rng(0)
    ref = rng.normal(5, 1, 5000)
    same = DriftMonitor(ref, window=500)
    shifted = DriftMonitor(ref, window=500)
    psi_same = psi_shift = None
    for x in rng.normal(5, 1, 500):
        psi_same = same.observe(float(x))
    for x in rng.normal(5 - math.log(100), 1, 500):
        psi_shift = shifted.observe(float(x))
    assert psi_same is not None and psi_same < 0.1
    assert psi_shift is not None and shifted.alerting(psi_shift)
    assert not same.alerting(psi_same)


def test_the_monitor_waits_for_a_full_window_and_then_slides():
    m = DriftMonitor(list(range(100)), window=3, bins=4)
    assert m.observe(1) is None and m.observe(2) is None
    assert m.observe(3) is not None
    m.observe(99)
    assert int(m.counts.sum()) == 3
    assert not m.alerting(None)


def test_the_monitor_needs_a_value_per_bin():
    with pytest.raises(ValueError):
        DriftMonitor([1.0, 2.0], bins=10)


def test_the_bug_turns_cents_into_whole_dollars_and_still_passes_the_schema():
    from api.train import card_stream

    event = next(e for e in card_stream(42) if e["amount_cents"] >= 100)
    bad = incident.corrupt(event)
    assert bad["amount_cents"] == event["amount_cents"] // 100
    assert event["amount_cents"] != bad["amount_cents"]
    validate({k: v for k, v in bad.items() if k != "ground_truth"}, "payment_attempt")


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    out = tmp_path_factory.mktemp("incident") / "m7_incident.json"
    assert incident.main(["--seed", "42", "--card-stride", "40", "--out", str(out)]) == 0
    return json.loads(out.read_text())


def test_a_small_replay_shows_the_incident_and_the_monitor(small):
    m = small["metrics"]
    assert small["task"] == "launch4-gate" and small["data_kind"] == "simulated"
    assert m["incident_window_events"]["value"] > 0
    assert m["undetected_corrupted_events"]["value"] == m["incident_window_events"]["value"]
    assert m["corrupted_events_before_fix"]["value"] <= m["undetected_corrupted_events"]["value"]
    assert m["detected"]["value"] is True
    assert m["excess_cost_while_corrupted_usd"]["value"] == m["detected_excess_cost_usd"]["value"]
    assert m["residual_excess_cost_after_fix_usd"]["value"] == 0
    assert m["undetected_frauds_approved"]["value"] >= m["baseline_frauds_approved"]["value"]
    for mode in incident.MODES:
        assert m[f"{mode}_frauds_approved"]["n"] == m["incident_window_frauds"]["value"]


def test_the_committed_incident_comes_from_a_clean_commit_and_tells_the_postmortem_story():
    env = json.loads(RESULT.read_text())
    m = env["metrics"]
    assert env["provenance"]["git_dirty"] is False and env["provenance"]["seed"] == 42
    config = incident.run_config(
        incident.CARD_STRIDE, incident.ServingModel.load(incident.MODEL_PATH), incident.load_costs()
    )
    assert env["provenance"]["config_hash"] == config_hash(config)
    assert m["detected"]["value"] is True
    assert m["baseline_alert_episodes"]["value"] == 0
    assert (
        m["baseline_max_psi"]["value"]
        < m["monitor_psi_threshold"]["value"]
        < m["psi_at_alert"]["value"]
    )
    assert m["corrupted_events_before_fix"]["value"] < m["undetected_corrupted_events"]["value"]
    assert m["undetected_excess_cost_usd"]["value"] > 0
    assert m["undetected_excess_cost_usd"]["value"] > m["detected_excess_cost_usd"]["value"]
    assert m["undetected_frauds_approved"]["value"] > m["detected_frauds_approved"]["value"]


def test_no_incident_metric_depends_on_the_clock_and_the_clock_fields_stay_out_of_the_hash():
    env = json.loads(RESULT.read_text())
    assert not any(isinstance(v, dict) and v.get("volatile") for v in env["metrics"].values())
    moved = copy.deepcopy(env)
    moved["created_at"] = env["created_at"] + 1000
    moved["provenance"]["runtime_seconds"] = env["provenance"]["runtime_seconds"] + 1000
    assert results_hash(moved) == results_hash(env)
    changed = copy.deepcopy(env)
    changed["metrics"]["detection_delay_minutes"]["value"] += 1
    assert results_hash(changed) != results_hash(env)
