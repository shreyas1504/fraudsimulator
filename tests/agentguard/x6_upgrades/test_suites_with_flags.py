"""X6 acceptance 1 (suite level, amended by REQ-11) and 3: with the upgrades on, the X2 and X3
suites fail exactly as recorded in the results file, and the upgraded firewall stays under the
50 ms p99 bound.

With the flags off the same suites run in the gate's regression step (``tests/agentguard``).
With them on, ``AGENTGUARD_UPGRADES`` points every policy load at the overlay the X6 experiment
wrote (dev-fitted XGBoost, C2-fitted calibrator and three-way policy, grounded verifier).
"""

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
OVERLAY = ROOT / "results" / "agentguard" / "x6_upgrades" / "upgrades.json"
RESULTS = ROOT / "results" / "agentguard" / "x6_upgrades.json"
_spec = importlib.util.spec_from_file_location("x6", ROOT / "experiments" / "x6_upgrades.py")
x6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x6)
SUITES = [
    "tests/agentguard/x2_firewall",
    "tests/agentguard/x2b_intent_v2",
    "tests/agentguard/x3_eval",
]


def test_every_failure_with_the_upgrades_on_is_the_recorded_one():
    """Acceptance 1 (amended, REQ-11): run the X2 and X3 suites live with every upgrade on and
    check the failures are exactly those recorded in the results file, nothing more or less."""
    assert OVERLAY.exists(), "run experiments/x6_upgrades.py first"
    recorded = json.loads(RESULTS.read_text())["metrics"]["x2_x3_suites"]["value"]
    assert recorded["suites"] == SUITES
    live = x6.run_suites(ROOT, SUITES, OVERLAY)
    assert live["failures"] == [f["test_id"] for f in recorded["upgrades_on"]["failures"]]
    assert live["passed"] == recorded["upgrades_on"]["passed"]


def test_suite_runner_reports_failures_and_passes_of_a_real_run(tmp_path):
    (tmp_path / "test_toy.py").write_text(
        "def test_ok():\n    assert True\n\n"
        "def test_bad():\n    assert False\n\n"
        "def test_also_ok():\n    pass\n"
    )
    out = x6.run_suites(tmp_path, ["test_toy.py"], None)
    assert out == {"passed": 2, "failures": ["test_toy.py::test_bad"]}


def test_the_overlay_really_switches_every_upgrade_on(monkeypatch):
    monkeypatch.setenv(upgrades.ENV, str(OVERLAY))
    doc = load_policy()
    assert doc["upgrades"] == {"behavior": True, "decision": True, "intent": True}
    fw = Firewall.from_policy(doc)
    assert type(fw.layer("L4").model).__name__ == "XGBoostBehaviorModel"
    assert type(fw.policy).__name__ == "CalibratedThreeWayPolicy"
    assert type(fw.layer("L3").verifier).__name__ == "GroundedIntentVerifier"


def test_p99_latency_with_the_upgrades_on_is_under_50ms(monkeypatch):
    monkeypatch.setenv(upgrades.ENV, str(OVERLAY))
    split = generate_split(SplitSpec("x6-latency", 300, 20, (1, 2, 3, 4, 5)), 4242)
    fw = Firewall.from_policy(load_policy(), keys=split.key_registry, key_owners=split.key_owners)
    run = run_payments(fw, split.payments())
    assert len(run.latency_ms) > 300
    assert float(np.percentile(run.latency_ms, 99)) < 50.0
