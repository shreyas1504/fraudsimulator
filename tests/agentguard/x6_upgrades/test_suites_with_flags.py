"""X6 acceptance 1 (suite level) and 3: the X2 and X3 suites pass with the upgrades on, and the
upgraded firewall stays under the 50 ms p99 bound.

With the flags off the same suites run in the gate's regression step (``tests/agentguard``).
With them on, ``AGENTGUARD_UPGRADES`` points every policy load at the overlay the X6 experiment
wrote (dev-fitted XGBoost, C2-fitted calibrator and three-way policy, grounded verifier).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import numpy as np

from agentguard import upgrades
from agentguard.bench.evaluate import run_payments
from agentguard.bench.generate import SplitSpec, generate_split
from agentguard.firewall import Firewall
from agentguard.layers.l2_policy import load_policy

ROOT = Path(__file__).resolve().parents[3]
OVERLAY = ROOT / "results" / "agentguard" / "x6_upgrades" / "upgrades.json"
SUITES = [
    "tests/agentguard/x2_firewall",
    "tests/agentguard/x2b_intent_v2",
    "tests/agentguard/x3_eval",
]


def test_x2_and_x3_suites_pass_with_every_upgrade_on():
    assert OVERLAY.exists(), "run experiments/x6_upgrades.py first"
    env = {**os.environ, upgrades.ENV: str(OVERLAY)}
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *SUITES],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    tail = "\n".join((r.stdout + r.stderr).splitlines()[-25:])
    assert r.returncode == 0, tail
    assert " passed" in tail and "skipped" not in tail.split(" passed")[-1], tail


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
