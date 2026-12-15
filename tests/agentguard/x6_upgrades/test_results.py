"""X6 acceptance 2: improvement vs launch 1 on a fresh split, as pre-registered
(docs/preregistration/x6-upgrades.md); a null or negative result is reported as such."""

from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

import yaml

from agentguard.bench.generate import split_seed

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "results" / "agentguard" / "x6_upgrades.json"
ART = ROOT / "results" / "agentguard" / "x6_upgrades"
EXPERIMENT = ROOT / "experiments" / "x6_upgrades.py"
CONFIG = ROOT / "configs" / "agentguard" / "x6.yaml"
X3 = ROOT / "results" / "agentguard" / "x3_eval.json"
SYSTEMS = ("launch1", "upgraded")


def _env() -> dict:
    return json.loads(RESULTS.read_text())


def test_config_uses_fresh_seeds_and_the_x3_split_sizes():
    cfg = yaml.safe_load(CONFIG.read_text())
    x3 = yaml.safe_load((ROOT / "configs" / "agentguard" / "eval.yaml").read_text())
    c2, e2 = cfg["splits"]["C2"], cfg["splits"]["E2"]
    assert c2["seed"] >= 9000 and e2["seed"] >= 9000 and c2["seed"] != e2["seed"]
    x3_seeds = {split_seed(x3["master_seed"], s) for s in ("dev", "cal", "eval")}
    assert not {c2["seed"], e2["seed"]} & x3_seeds
    for mine, theirs in ((c2, x3["splits"]["cal"]), (e2, x3["splits"]["eval"])):
        assert mine["benign"] == theirs["benign"]
        assert mine["attacks_per_type"] == theirs["attacks_per_type"]
        assert mine["variants"] == theirs["variants"]
    assert not set(cfg["held_out_variants"]) & set(c2["variants"])


def test_e2_is_never_touched_while_fitting_or_calibrating():
    tree = ast.parse(EXPERIMENT.read_text())
    prepare = next(
        n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "prepare"
    )
    names = {n.id for n in ast.walk(prepare) if isinstance(n, ast.Name)}
    strings = {
        n.value
        for n in ast.walk(prepare)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }
    assert not any("e2" in x.lower() for x in names | strings), "prepare() must not see E2"


def test_results_report_both_systems_and_the_paired_difference():
    env = _env()
    m = env["metrics"]
    assert env["task"] == "x6-upgrades"
    assert env["preregistration"] == "docs/preregistration/x6-upgrades.md"
    for s in SYSTEMS:
        sysm = m["systems"]["value"][s]
        for k in ("macro_catch_rate", "confirmations_per_1000", "false_block_rate"):
            assert {"value", "ci_low", "ci_high"} <= set(sysm[k]), (s, k)
    d = m["macro_catch_rate_difference"]
    assert {"value", "ci_low", "ci_high"} <= set(d)
    assert d["ci_low"] <= d["value"] <= d["ci_high"]
    assert d["resamples"] == 1000 and d["direction"] == "upgraded - launch1"
    a = m["systems"]["value"]["upgraded"]["macro_catch_rate"]["value"]
    b = m["systems"]["value"]["launch1"]["macro_catch_rate"]["value"]
    assert abs(d["value"] - (a - b)) < 1e-12
    for k in ("p99_latency_ms_upgraded", "p99_latency_ms_launch1"):
        assert m[k]["volatile"] is True and m[k]["value"] > 0


def test_preregistered_verdicts_follow_from_the_numbers():
    m = _env()["metrics"]
    sysv = m["systems"]["value"]
    d = m["macro_catch_rate_difference"]
    met = m["preregistered_thresholds_met"]["value"]
    assert met["non_inferiority"] is (d["ci_low"] >= -0.01)
    assert met["improvement_claim"] is (d["value"] >= 0.02 and d["ci_low"] > 0)
    assert met["friction_both"] is all(
        sysv[s]["confirmations_per_1000"]["value"] <= 2.0 for s in SYSTEMS
    )
    assert met["false_block_upgraded"] is (sysv["upgraded"]["false_block_rate"]["value"] <= 0.001)
    lat = m["latency_thresholds_met"]["value"]
    assert lat["p99_under_50ms_upgraded"] is (m["p99_latency_ms_upgraded"]["value"] < 50.0)
    verdict = m["verdict"]["value"]
    if not met["non_inferiority"]:
        assert verdict == "regression"
    elif met["improvement_claim"]:
        assert verdict == "improvement"
    else:
        assert verdict == "no demonstrated improvement"
    on_failures = m["x2_x3_suites"]["value"]["upgrades_on"]["failures"]
    assert m["enable_upgrades_by_default"]["value"] is (met["non_inferiority"] and not on_failures)


def test_suite_outcomes_with_the_upgrades_off_and_on_are_recorded():
    """Acceptance 1 (amended, REQ-11): off, every X2 and X3 test passes; on, every failure is
    recorded with its test id and a diagnosed mechanism."""
    m = _env()["metrics"]
    suites = m["x2_x3_suites"]["value"]
    assert suites["suites"] == [
        "tests/agentguard/x2_firewall",
        "tests/agentguard/x2b_intent_v2",
        "tests/agentguard/x3_eval",
    ]
    off, on = suites["upgrades_off"], suites["upgrades_on"]
    assert off["failures"] == [] and off["passed"] > 0
    assert off["passed"] == on["passed"] + len(on["failures"])
    ids = [f["test_id"] for f in on["failures"]]
    assert ids == sorted(ids) and len(set(ids)) == len(ids)
    for f in on["failures"]:
        assert f["test_id"].startswith(tuple(suites["suites"])) and "::" in f["test_id"]
        assert len(f["mechanism"]) > 40 and "undiagnosed" not in f["mechanism"], f


def test_launch1_is_the_x3_configuration_refitted_identically():
    m = _env()["metrics"]
    x3 = json.loads(X3.read_text())["metrics"]["l4_fit"]["value"]
    assert m["launch1_l4_fit"]["value"] == x3


def test_artifacts_are_recorded_with_their_hashes():
    m = _env()["metrics"]
    art = m["artifacts"]["value"]
    for name in ("upgrades.json", "l4_xgboost.json"):
        blob = (ART / name).read_bytes()
        assert art[name] == hashlib.sha256(blob).hexdigest(), name
    overlay = json.loads((ART / "upgrades.json").read_text())
    assert overlay["upgrades"] == {"behavior": True, "decision": True, "intent": True}
    assert m["calibration"]["value"]["upgraded"]["split"] == "C2"
    assert m["upgraded_fit"]["value"]["behavior"]["split"] == "dev"


def test_baselines_are_scored_on_e2():
    m = _env()["metrics"]
    b = m["baselines"]["value"]
    assert set(b) == {"approve_all", "amount_rule"}
    assert b["approve_all"]["macro_catch_rate"]["value"] == 0.0
