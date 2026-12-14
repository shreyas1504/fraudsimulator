"""Acceptance 8 (latency, results file) and 9 (the 3-line SDK example runs)."""

from __future__ import annotations

import doctest
import json
import subprocess
import sys
from pathlib import Path

import agentguard
from contracts.results import validate_envelope

ROOT = Path(__file__).resolve().parents[3]
REQUIRED = [
    "p99_latency_ms",
    "p50_latency_ms",
    "l1_reject_rate_mutated",
    "l1_accept_rate_valid",
    "log_tamper_detection_rate",
    "intent_catch_rate_planted",
    "intent_false_mismatch_rate",
    "reason_trace_coverage",
]


def test_sdk_example_in_the_package_docstring_runs():
    res = doctest.testmod(agentguard, verbose=False)
    assert res.attempted >= 3 and res.failed == 0


def test_sdk_is_three_lines(sim):
    from agentguard import Firewall

    s = sim.generate(1, benign_only=True)[0]
    sub = s.submissions[0]
    # --- the README example: import, construct, check ---
    fw = Firewall.default(keys=sim.key_registry)
    decision = fw.check(s.intent, sub.cart, {"event_ts": sub.event.event_ts})
    assert decision.action.value in ("approve", "step_up", "decline")


def test_p99_latency_on_mixed_stream_is_under_budget(sim, context_for):
    from agentguard import Firewall
    from agentguard.sim import Simulator

    other = Simulator(sim.config, seed=12)
    fw = Firewall.default(keys=other.key_registry)  # the stream's own users
    stream = other.generate(1200)
    decisions = [
        fw.check(s.intent, sub.cart, context_for(s, sub)) for s in stream for sub in s.submissions
    ]
    # not vacuous: the full path runs (approvals pass all four layers), and every action occurs
    assert {d.action.value for d in decisions} == {"approve", "step_up", "decline"}
    lat = sorted(d.latency_ms for d in decisions)
    p99 = lat[int(0.99 * (len(lat) - 1))]
    assert p99 < 50.0, p99


def test_experiment_writes_a_valid_envelope_with_the_required_metrics(tmp_path):
    out = tmp_path / "x2.json"
    subprocess.run(
        [sys.executable, "experiments/x2_latency.py", "--seed", "42", "--quick", "--out", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    env = json.loads(out.read_text())
    validate_envelope(env)
    for k in REQUIRED:
        assert k in env["metrics"], k
    assert env["preregistration"] == "docs/preregistration/x2-firewall.md"
    assert env["metrics"]["p99_latency_ms"].get("volatile") is True
    assert env["provenance"]["seed"] == 42
