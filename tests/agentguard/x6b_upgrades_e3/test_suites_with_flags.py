"""X6b acceptance 3 (live): with every upgrade on, the X2 and X3 suites fail exactly as recorded
in the results file; and the upgraded firewall stays under the 50 ms p99 bound."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np

from agentguard import upgrades
from agentguard.bench.evaluate import run_payments
from agentguard.bench.generate import SplitSpec, generate_split
from agentguard.firewall import Firewall
from agentguard.layers.l2_policy import load_policy

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / "results" / "agentguard" / "x6b_upgrades_e3" / "upgrades.json"
RESULTS = ROOT / "results" / "agentguard" / "x6b_upgrades_e3.json"
_spec = importlib.util.spec_from_file_location("x6b", ROOT / "experiments" / "x6b_upgrades_e3.py")
x6b = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x6b)


def test_every_failure_with_the_upgrades_on_is_the_recorded_one():
    recorded = json.loads(RESULTS.read_text())["metrics"]["x2_x3_suites"]["value"]
    assert recorded["suites"] == x6b.SUITES
    live = x6b.run_suites(ROOT, x6b.SUITES, OVERLAY)
    assert live["failures"] == [f["test_id"] for f in recorded["upgrades_on"]["failures"]]
    assert live["passed"] == recorded["upgrades_on"]["passed"]


def test_the_overlay_switches_every_upgrade_on_with_the_fixes(monkeypatch):
    monkeypatch.setenv(upgrades.ENV, str(OVERLAY))
    doc = load_policy()
    assert doc["upgrades"] == {"behavior": True, "decision": True, "intent": True}
    fw = Firewall.from_policy(doc)
    model = fw.layer("L4").model
    assert type(model).__name__ == "XGBoostBehaviorModel"
    assert "monotone_constraints" in model.booster.save_config()
    assert type(fw.policy).__name__ == "CalibratedThreeWayPolicy"
    assert type(fw.layer("L3").verifier).__name__ == "GroundedIntentVerifier"


def test_p99_latency_with_the_upgrades_on_is_under_50ms(monkeypatch):
    monkeypatch.setenv(upgrades.ENV, str(OVERLAY))
    split = generate_split(SplitSpec("x6b-latency", 300, 20, (1, 2, 3, 4, 5)), 4242)
    fw = Firewall.from_policy(load_policy(), keys=split.key_registry, key_owners=split.key_owners)
    run = run_payments(fw, split.payments())
    assert len(run.latency_ms) > 300
    assert float(np.percentile(run.latency_ms, 99)) < 50.0
