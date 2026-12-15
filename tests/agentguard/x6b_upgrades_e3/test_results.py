"""X6b acceptances 3 and 4, from the results file: suite outcomes with the upgrades off and on,
and every pre-registered criterion against launch 1 on E3 with CIs; a regression reported as one
(docs/preregistration/x6b-upgrades-e3.md)."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "results" / "agentguard" / "x6b_upgrades_e3.json"
ART = ROOT / "results" / "agentguard" / "x6b_upgrades_e3"
EXPERIMENT = ROOT / "experiments" / "x6b_upgrades_e3.py"
MANIFEST = ART / "splits_manifest.json"
X3 = ROOT / "results" / "agentguard" / "x3_eval.json"
PAIR = ("launch1", "upgraded")
SYSTEMS = ("launch1", "upgraded", "launch1_x3_rule")
X6_FAILED = (
    "tests/agentguard/x2_firewall/test_l4_behavior.py::"
    "test_default_model_scores_new_device_abroad_above_a_familiar_session",
    "tests/agentguard/x2_firewall/test_latency_and_sdk.py::"
    "test_sdk_example_in_the_package_docstring_runs",
    "tests/agentguard/x2_firewall/test_state_store.py::"
    "test_firewall_decisions_are_identical_on_both_stores",
)


@pytest.fixture(scope="module")
def env() -> dict:
    return json.loads(RESULTS.read_text())


def _ci(m: dict) -> None:
    assert {"value", "ci_low", "ci_high"} <= set(m), m
    assert m["ci_low"] <= m["value"] + 1e-12 and m["value"] <= m["ci_high"] + 1e-12, m


def test_e3_is_never_touched_while_fitting_or_calibrating():
    tree = ast.parse(EXPERIMENT.read_text())
    for fn in ("prepare", "fit_dev", "calibrate_system"):
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn)
        names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        strs = {
            n.value
            for n in ast.walk(node)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)
        }
        assert not any("e3" in x.lower() for x in names | strs), f"{fn}() must not see E3"


def test_envelope_and_the_e3_split_is_the_committed_one(env):
    assert env["task"] == "x6b-upgrades-e3"
    assert env["preregistration"] == "docs/preregistration/x6b-upgrades-e3.md"
    man = json.loads(MANIFEST.read_text())["splits"]
    splits = env["metrics"]["splits"]["value"]
    for name in ("C3", "E3"):
        assert splits[name]["stream_hash"] == man[name]["stream_hash"]
        assert splits[name]["seed"] == man[name]["seed"]


def test_every_metric_for_every_system_has_a_ci(env):
    sysv = env["metrics"]["systems"]["value"]
    assert set(sysv) == set(SYSTEMS)
    for s in SYSTEMS:
        for k in ("macro_catch_rate", "confirmations_per_1000", "false_block_rate"):
            _ci(sysv[s][k])
        parts = sysv[s]["confirmations"]
        for k in ("rule_floor", "score", "total"):
            _ci(parts[k])
        assert parts["rule_floor"]["value"] + parts["score"]["value"] == pytest.approx(
            parts["total"]["value"]
        )
        assert parts["total"]["value"] == pytest.approx(sysv[s]["confirmations_per_1000"]["value"])


def test_paired_difference_is_upgraded_minus_launch1(env):
    m = env["metrics"]
    d = m["macro_catch_rate_difference"]
    _ci(d)
    assert d["resamples"] == 1000 and d["direction"] == "upgraded - launch1" and d["split"] == "E3"
    sysv = m["systems"]["value"]
    l1, up = (sysv[s]["macro_catch_rate"]["value"] for s in PAIR)
    assert d["value"] == pytest.approx(up - l1, abs=1e-12)  # upgraded - launch1
    for s in PAIR:
        assert (
            m[f"p99_latency_ms_{s}"]["volatile"] is True and m[f"p99_latency_ms_{s}"]["value"] > 0
        )


def test_criteria_and_verdict_follow_from_the_numbers(env):
    m = env["metrics"]
    sysv = m["systems"]["value"]
    d = m["macro_catch_rate_difference"]
    met = m["preregistered_criteria"]["value"]
    assert met["1_non_inferiority"] is (d["ci_low"] >= -0.01)
    assert met["2_improvement_claim"] is (d["value"] >= 0.02 and d["ci_low"] > 0)
    assert met["3a_score_friction_both"] is all(
        sysv[s]["confirmations"]["score"]["value"] <= 2.0 for s in PAIR
    )
    assert met["3b_total_friction_both"] is all(
        sysv[s]["confirmations"]["total"]["value"] <= 2.0 for s in PAIR
    )
    assert met["5_false_block_upgraded"] is (sysv["upgraded"]["false_block_rate"]["value"] <= 0.001)
    lat = m["latency_criterion"]
    assert lat["volatile"] is True
    assert lat["value"]["4_p99_under_50ms_upgraded"] is (m["p99_latency_ms_upgraded"]["value"] < 50)
    overall = all(
        met[k]
        for k in (
            "1_non_inferiority",
            "3a_score_friction_both",
            "3b_total_friction_both",
            "5_false_block_upgraded",
        )
    )
    assert m["overall"]["value"] == ("met" if overall else "missed")
    if not met["1_non_inferiority"]:
        assert m["verdict"]["value"] == "regression"
    elif met["2_improvement_claim"]:
        assert m["verdict"]["value"] == "improvement"
    else:
        assert m["verdict"]["value"] == "no demonstrated improvement"
    fails = m["x2_x3_suites"]["value"]["upgrades_on"]["failures"]
    assert m["enable_upgrades_by_default"]["value"] is (
        met["1_non_inferiority"] and overall and not fails
    )


def test_latency_criterion_is_volatile_and_kept_out_of_the_hash(env):
    from contracts.results import results_hash

    m = json.loads(json.dumps(env))
    h = results_hash(m)
    m["metrics"]["p99_latency_ms_upgraded"]["value"] += 1.0
    m["metrics"]["latency_criterion"]["value"]["4_p99_under_50ms_upgraded"] ^= True
    assert results_hash(m) == h


def test_calibration_uses_c3_and_the_three_fixes_as_preregistered(env):
    m = env["metrics"]
    cal = m["calibration"]["value"]
    assert {c["split"] for c in cal.values()} == {"C3"}
    assert cal["launch1"]["rule_floor_separate"] is True
    assert cal["upgraded"]["rule_floor_separate"] is True
    assert cal["launch1_x3_rule"]["rule_floor_separate"] is False
    dec = cal["upgraded"]["decision"]
    assert dec["weights"] == {"attack_base_rate": 0.30, "per_session_total": 1.0}
    assert dec["weighted_attack_share"] == pytest.approx(0.30)
    beh = m["upgraded_fit"]["value"]["behavior"]
    assert beh["split"] == "dev" and beh["monotone_constraints"] == "(" + ",".join(["1"] * 12) + ")"
    x3 = json.loads(X3.read_text())["metrics"]["l4_fit"]["value"]
    assert m["launch1_l4_fit"]["value"] == x3


def test_suite_outcomes_with_the_upgrades_off_and_on_are_recorded(env):
    suites = env["metrics"]["x2_x3_suites"]["value"]
    off, on = suites["upgrades_off"], suites["upgrades_on"]
    assert off["failures"] == [] and off["passed"] > 0
    assert off["passed"] == on["passed"] + len(on["failures"])
    for f in on["failures"]:
        assert f["test_id"].startswith(tuple(suites["suites"])) and "::" in f["test_id"]
        assert len(f["mechanism"]) > 40 and "undiagnosed" not in f["mechanism"], f
    failed = {f["test_id"] for f in on["failures"]}
    x6 = suites["x6_failures_now"]
    assert set(x6) == set(X6_FAILED)
    for t in X6_FAILED:
        assert x6[t] == ("failed" if t in failed else "passed")


def test_artifacts_are_recorded_with_their_hashes(env):
    art = env["metrics"]["artifacts"]["value"]
    for name in ("upgrades.json", "l4_xgboost.json"):
        assert art[name] == hashlib.sha256((ART / name).read_bytes()).hexdigest(), name
    overlay = json.loads((ART / "upgrades.json").read_text())
    assert overlay["upgrades"] == {"behavior": True, "decision": True, "intent": True}


def test_baselines_are_scored_on_e3(env):
    b = env["metrics"]["baselines"]["value"]
    assert set(b) == {"approve_all", "amount_rule"}
    assert b["approve_all"]["macro_catch_rate"]["value"] == 0.0
