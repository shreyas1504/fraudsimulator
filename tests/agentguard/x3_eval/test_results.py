"""X3 results files: every pre-registered metric, threshold bookkeeping recomputed from the
values, calibration and fitting kept off the evaluation split, figures from JSON only, and the
scoring script reproducing the published numbers on a regenerated bench."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contracts.events import ATTACK_TYPES

ROOT = Path(__file__).resolve().parents[3]
RES = ROOT / "results" / "agentguard"
SINGLE = ("L1", "L2", "L3", "L4")
BASELINES = ("approve_all", "amount_rule", "random_step_up")


@pytest.fixture(scope="module")
def ev():
    return json.loads((RES / "x3_eval.json").read_text())


@pytest.fixture(scope="module")
def ad():
    return json.loads((RES / "x3_adaptive.json").read_text())


def test_eval_results_carry_every_preregistered_metric(ev):
    m = ev["metrics"]
    assert ev["preregistration"] == "docs/preregistration/x3-eval.md"
    ns = m["north_star_macro_catch_rate"]
    assert {"value", "ci_low", "ci_high"} <= set(ns) and ns["ci_low"] <= ns["value"] <= ns[
        "ci_high"
    ]
    assert set(m["per_attack_catch_rate"]["value"]) == set(ATTACK_TYPES)
    for k in ("confirmations_per_1000", "false_block_rate"):
        assert {"value", "ci_low", "ci_high", "n"} <= set(m[k])
    assert m["p99_latency_ms"]["volatile"] is True and m["p99_latency_ms"]["unit"] == "ms"
    abl = m["ablation"]["value"]
    assert set(abl) == {"full", *SINGLE, "L1+L2+L3", *BASELINES}
    for res in abl.values():
        assert set(res["per_attack"]) == set(ATTACK_TYPES)
        assert "confirmations_per_1000" in res and "macro_catch_rate" in res
    assert abl["approve_all"]["macro_catch_rate"]["value"] == 0.0
    assert m["sensitivity_human_miss_10pct"]["exploratory"] is True


def test_threshold_bookkeeping_follows_the_preregistration(ev):
    m = ev["metrics"]
    cfg = ev["metrics"]["eval_config"]["value"]
    ns, conf = m["north_star_macro_catch_rate"], m["confirmations_per_1000"]
    met = m["preregistered_thresholds_met"]["value"]
    assert met["north_star"] is (
        ns["value"] >= cfg["north_star_min"]
        and ns["ci_low"] >= cfg["north_star_ci_low_min"]
        and conf["value"] <= cfg["friction_budget_per_1000"]
    )
    assert met["false_block"] is (m["false_block_rate"]["value"] <= cfg["false_block_max"])
    diffs = m["paired_difference_vs_full"]["value"]
    assert met["full_beats_each_layer"] is all(diffs[x]["ci_low"] > 0 for x in SINGLE)
    full = m["ablation"]["value"]["full"]["macro_catch_rate"]["value"]
    assert met["full_beats_baselines"] is all(
        full > m["ablation"]["value"][b]["macro_catch_rate"]["value"]
        for b in ("amount_rule", "approve_all")
    )
    gaps = m["heldout_gap"]["value"]
    assert set(gaps) == set(ATTACK_TYPES)
    assert met["heldout_within_gap"] is all(g <= cfg["heldout_gap_max"] for g in gaps.values())
    lat = m["latency_thresholds_met"]
    assert lat["volatile"] is True
    assert lat["value"]["p99_under_50ms"] is (m["p99_latency_ms"]["value"] < 50.0)


def test_fit_and_calibration_never_touch_the_evaluation_split(ev):
    m = ev["metrics"]
    assert m["l4_fit"]["split"] == "dev" and m["amount_rule_threshold_cents"]["split"] == "dev"
    cal = m["calibration"]
    assert cal["split"] == "cal"
    for name, c in cal["value"].items():
        assert m["ablation"]["value"][name]["threshold"] == c["threshold"]
    policy = m["policy_full"]["value"]
    assert policy["decision"]["min_step_up_probability"] == cal["value"]["full"]["threshold"]
    assert policy["l4"]["weights"] == m["l4_fit"]["value"]["weights"]
    man = m["bench_manifest"]["value"]["splits"]
    assert set(man) == {"dev", "cal", "eval"} and len({s["seed"] for s in man.values()}) == 3


def test_adaptive_results_are_monotone_and_hardening_is_judged_as_registered(ad):
    m = ad["metrics"]
    budgets = m["budgets"]["value"]
    assert budgets == [10, 50, 250, 1000]
    for key in ("evasion_before", "evasion_after"):
        for t, curve in m[key]["value"].items():
            vals = [curve[str(b)] for b in budgets]
            assert vals == sorted(vals), (key, t)
    h = m["hardening"]
    assert h["split"] == "adaptive-dev" and h["calibrated_on"] == "cal"
    met = m["preregistered_thresholds_met"]["value"]
    gain = m["adaptive_config"]["value"]["hardening_gain_min"]
    floor = m["adaptive_config"]["value"]["hardening_min_evasion"]
    for t, b in m["evasion_before"]["value"].items():
        a = m["evasion_after"]["value"][t]
        want = None if b["1000"] <= floor else (b["1000"] - a["1000"] >= gain)
        assert met["hardening_gain"][t] == want
    assert met["non_decreasing"] is True
    from contracts.results import results_hash

    ev = json.loads((RES / "x3_eval.json").read_text())
    assert m["source_eval"]["value"] == results_hash(ev)  # run against the committed eval


def test_figures_are_regenerated_from_the_results_json_only(tmp_path):
    from agentguard.bench.figures import render

    heat, curve = tmp_path / "h.svg", tmp_path / "c.svg"
    render(RES / "x3_eval.json", RES / "x3_adaptive.json", heat, curve)
    assert heat.read_bytes() == (RES / "figures" / "x3_heatmap.svg").read_bytes()
    assert curve.read_bytes() == (RES / "figures" / "x3_evasion.svg").read_bytes()


def test_scoring_script_reproduces_the_published_numbers_on_a_regenerated_bench(
    ev, tmp_path, capsys
):
    from agentguard.bench import score
    from agentguard.bench.generate import build, load_eval_config, write_split

    split = build(load_eval_config(), ("eval",))["eval"]
    man = ev["metrics"]["bench_manifest"]["value"]["splits"]["eval"]
    assert split.hash() == man["stream_hash"]
    write_split(split, tmp_path)
    dec = RES / "x3_eval_decisions_full.jsonl.gz"
    assert score.main(["--bench", str(tmp_path), "--split", "eval", "--decisions", str(dec)]) == 0
    out = json.loads(capsys.readouterr().out)
    full = ev["metrics"]["ablation"]["value"]["full"]
    assert out["macro_catch_rate"] == full["macro_catch_rate"]
    assert out["per_attack"] == full["per_attack"]
    assert out["confirmations_per_1000"] == full["confirmations_per_1000"]
    assert out["false_block_rate"] == full["false_block_rate"]


def test_results_carry_the_readme_headline_metric_names(ev, ad):
    import yaml

    spec = yaml.safe_load((ROOT / "docs" / "readme_headlines.yaml").read_text())
    for h in spec["headlines"]:
        if h["file"].endswith(("x3_eval.json", "x3_adaptive.json")):
            env = ev if h["file"].endswith("x3_eval.json") else ad
            assert set(h["required"]) <= set(env["metrics"]), h["id"]
    m = ev["metrics"]
    assert m["macro_catch_rate"]["value"] == m["north_star_macro_catch_rate"]["value"]
    assert m["confirmations_per_1000_benign"]["value"] == m["confirmations_per_1000"]["value"]
    top = ad["metrics"]["evasion_before"]["value"]
    want = sum(c["1000"] for c in top.values()) / len(top)
    assert ad["metrics"]["evasion_rate_unhardened_max_budget"]["value"] == want
