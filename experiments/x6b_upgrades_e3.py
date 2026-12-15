"""X6b: the lab's upgrades with the three pre-registered fixes versus launch 1, on a fresh split E3.

    python experiments/x6b_upgrades_e3.py --seed 42
    python experiments/x6b_upgrades_e3.py --seed 42 --prepare-only --out <scratch>/x.json

Protocol (docs/preregistration/x6b-upgrades-e3.md, constants in configs/agentguard/x6b.yaml):
1. dev only (X3's development split, unchanged): refit launch 1's logistic L4 exactly as X3 did,
   and fit the M3 XGBoost with a +1 monotone constraint on every L4 feature (fix C);
2. C3 only (seed 9101): for the upgraded system, fit the isotonic calibrator with base-rate
   weights (fix B: each session weighs 1 in total, attack sessions 30% of the total weight) and
   pick M4's three-way rule as X6 did; then every system's step-up threshold, the lowest within
   2 score confirmations per 1,000 benign payments, rule-floor step-ups left out (fix A), and for
   launch1_x3_rule X3's original rule (total confirmations);
3. the X2 and X3 test suites with the upgrades off and on (task acceptance 3);
4. E3 once (seed 9102, variants 4-5 held out of everything before): every system plus the
   approve-all and amount-rule baselines; confirmations split into rule floor and score; paired
   bootstrap of the macro catch-rate difference (upgraded - launch1); per-criterion verdicts;
5. write results/agentguard/x6b_upgrades_e3.json and, next to it, x6b_upgrades_e3/ with the
   XGBoost model and the overlay that switches every upgrade on (AGENTGUARD_UPGRADES).

``--prepare-only`` stops after step 3 (E3 is never generated): it writes the model and overlay
next to ``--out`` and prints the suite failures, so that a failure can be diagnosed before E3.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard import upgrades  # noqa: E402
from agentguard.bench.evaluate import (  # noqa: E402
    calibrate,
    fit_l4,
    policy_doc,
    rule_floor_mask,
    run_split,
)
from agentguard.bench.generate import (  # noqa: E402
    BenchSplit,
    SplitSpec,
    build,
    generate_split,
    load_eval_config,
    manifest_entry,
)
from agentguard.bench.score import _ci, bootstrap_macro, caught_by_type, outcomes, score  # noqa: E402
from agentguard.decision import base_rate_weights, fit_weighted_isotonic  # noqa: E402
from agentguard.layers.l2_policy import load_policy  # noqa: E402
from agentguard.layers.l4_behavior import XGBoostBehaviorModel  # noqa: E402
from contracts.results import build_envelope, write_results  # noqa: E402

_spec = importlib.util.spec_from_file_location("x6", ROOT / "experiments" / "x6_upgrades.py")
x6 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(x6)

PREREG = "docs/preregistration/x6b-upgrades-e3.md"
CONFIG = ROOT / "configs" / "agentguard" / "x6b.yaml"
OUT = ROOT / "results" / "agentguard" / "x6b_upgrades_e3.json"
ART = "x6b_upgrades_e3"  # folder next to --out
MODEL = "l4_xgboost.json"
OVERLAY = "upgrades.json"
PAIR = ("launch1", "upgraded")
SUITES = x6.SUITES
run_suites = x6.run_suites
X6_FAILED = tuple(x6.MECHANISMS)
# Why an X2/X3 test fails with every X6b upgrade on, diagnosed from the --prepare-only run
# (development split and C3 only, before E3 existed). Unlisted failures are "undiagnosed", which
# the results test refuses.
_GATE = (
    "With the decision upgrade the overlay's three-way rule is the cut-off pair M4's search chose "
    "on C3 (step up at calibrated p >= 0, decline at p >= 1), picked as in X6 on C3 payments that "
    "are 77% fraud while the calibrator is fitted at the 30% base rate (fix B). In the experiment "
    "each system's friction gate (min_step_up_probability on the raw score, calibrated on C3) "
    "keeps low scores approved; the overlay carries only the upgrades, so the test runs at the "
    "default gate of 0 and "
)
_X2 = "tests/agentguard/x2_firewall/"
MECHANISMS: dict[str, str] = {
    _X2 + "test_decision_trace.py::test_every_action_has_a_valid_non_empty_trace_naming_a_layer": (
        _GATE + "no payment is approved, so the test never sees all three actions."
    ),
    _X2 + "test_l1_crypto.py::test_untouched_valid_mandates_are_accepted_by_l1": (
        _GATE + "a valid mandate L1 accepts is stepped up instead of approved."
    ),
    _X2 + "test_l1_crypto.py::test_replayed_cart_nonce_is_declined": (
        _GATE + "the first, valid use of the nonce is stepped up before the replay is declined."
    ),
    _X2 + "test_l2_policy.py::test_split_purchase_each_fits_but_together_exceed_the_cap": (
        _GATE + "the purchases within the cap are stepped up instead of approved."
    ),
    _X2 + "test_l2_policy.py::test_max_payments_is_enforced": (
        _GATE + "the payments within the limit are stepped up instead of approved."
    ),
    _X2 + "test_l2_policy.py::test_declined_payments_do_not_consume_the_budget": (
        _GATE + "the payment after the declines is stepped up instead of approved."
    ),
    _X2 + "test_l2_policy.py::test_agent_velocity_steps_up": (
        _GATE + "the payments before the velocity limit are stepped up, so no approval precedes "
        "the velocity step-up."
    ),
    _X2 + "test_l2_policy.py::test_velocity_ignores_payments_later_than_now": (
        _GATE + "the in-order payment is stepped up instead of approved."
    ),
    _X2 + "test_l4_behavior.py::"
    "test_default_model_scores_new_device_abroad_above_a_familiar_session": (
        _GATE + "the history-building payments are stepped up. Beyond that, the monotone XGBoost "
        "(fix C) scores the new-device, abroad, new-agent payment equal to the familiar one "
        "(0.1104 both): the constraint forbids a lower score, but the dev-fitted trees do not "
        "split on these features there, and the test needs a strictly higher score."
    ),
    _X2 + "test_latency_and_sdk.py::test_p99_latency_on_mixed_stream_is_under_budget": (
        _GATE + "the mixed stream has no approvals, so the test's check that all three actions "
        "occur fails; latency itself is within budget."
    ),
    _X2 + "test_latency_and_sdk.py::test_sdk_example_in_the_package_docstring_runs": (
        _GATE + "the docstring example's approval is stepped up, so one of its checks fails."
    ),
    _X2 + "test_state_store.py::test_firewall_decisions_are_identical_on_both_stores": (
        _GATE + "the stream has no approvals, and the test needs all three actions on both stores."
    ),
}


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    return yaml.safe_load(path.read_text())


def fresh_split(cfg: dict[str, Any], name: str) -> BenchSplit:
    s = cfg["splits"][name]
    spec = SplitSpec(name, int(s["benign"]), int(s["attacks_per_type"]), tuple(s["variants"]))
    return generate_split(spec, cfg["master_seed"], seed=int(s["seed"]))


# 1. dev ---------------------------------------------------------------------------------------
def fit_dev(cfg: dict, x3: dict, art: Path) -> dict[str, Any]:
    """Launch 1's L4 refit (as X3) and the monotone XGBoost L4 (fix C), on X3's dev split only."""
    dev = build(x3, ("dev",))["dev"]
    pay = dev.payments()
    base = load_policy(ROOT / x3["policy"])
    run = run_split(dev, base, list(x3["configs"]["full"]), features=True)
    X = [f for _, f in run.features]
    y = [int(pay[k].label == "fraud") for k, _ in run.features]
    logistic = fit_l4(X, y)
    weights, bias = logistic.weights(), float(logistic.intercept_)
    xgb = XGBoostBehaviorModel.fit_new(
        X, y, seed=int(cfg["behavior"]["seed"]), monotone=bool(cfg["fixes"]["monotone"])
    )
    xgb.save(art / MODEL)
    benign = [p.submission.cart.cart.total_cents for p in pay if p.label == "benign"]
    return {
        "launch1_doc": policy_doc(base, l4_weights=weights, l4_bias=bias),
        "launch1_l4_fit": {"weights": weights, "bias": bias},
        "xgboost": {
            "params": xgb.params,
            "seed": xgb.seed,
            "n": len(y),
            "n_fraud": int(sum(y)),
            "monotone_constraints": xgb.params.get("monotone_constraints"),
        },
        "amount_threshold": int(np.percentile(benign, x3["amount_rule_percentile"])),
    }


# 2. C3 (one worker per system) ------------------------------------------------------------------
def calibrate_system(name: str, flags: dict, doc: dict, model: str, cfg: dict, x3: dict) -> dict:
    """Fit the decision upgrade (if on, fix B) and the step-up threshold (fix A) on C3 only."""
    split = fresh_split(cfg, "C3")
    layers = list(x3["configs"]["full"])
    doc = copy.deepcopy(doc)
    doc["upgrades"] = {f: bool(flags[f]) for f in upgrades.FLAGS}
    if flags["behavior"]:
        doc["l4"]["model_path"] = model
    separate = bool(flags["rule_floor_separate"])
    info: dict[str, Any] = {
        "split": "C3",
        "flags": doc["upgrades"],
        "rule_floor_separate": separate,
    }
    if flags["decision"]:
        doc["upgrades"]["decision"] = False  # record the firewall's probabilities first
        rec = run_split(split, policy_doc(doc, threshold=0.0), layers, record=True)
        pay = split.payments()
        p = np.array([x[0] for x in rec.inputs])
        amount = np.array([x[1] for x in rec.inputs]) / 100.0
        y = np.array([int(x.label == "fraud") for x in pay])
        attack = np.array([x.session.attack_type is not None for x in pay])
        rate = float(cfg["fixes"]["attack_base_rate"])
        w = base_rate_weights([x.session.session_id for x in pay], attack, rate)
        from fraudlab.decision.policy import best_single_threshold, search_three_way

        cal = fit_weighted_isotonic(p, y, w)
        q = cal.transform(p)
        single, _ = best_single_threshold(y, q, amount, x6._cost(doc))
        lab, search = search_three_way(y, q, amount, x6._cost(doc), single)
        doc["upgrades"]["decision"] = True
        doc["decision"]["calibrator"] = cal.to_dict()
        doc["decision"]["three_way"] = {
            "mode": lab.mode,
            "t_step": x6._finite(lab.t_step),
            "t_decline": x6._finite(lab.t_decline),
        }
        info["decision"] = {
            "calibrator": "isotonic",
            "weights": {"attack_base_rate": rate, "per_session_total": 1.0},
            "weighted_attack_share": float(w[attack].sum() / w.sum()),
            "payment_fraud_share_unweighted": float(y.mean()),
            "knots": len(cal.x),
            "n": len(y),
            "n_fraud": int(y.sum()),
            "single_threshold": x6._finite(single),
            "search": {k: x6._json_safe(v) for k, v in search.items()},
            "chosen": lab.mode,
        }
    budget = cfg["score_friction_per_1000"] if separate else cfg["total_friction_per_1000"]
    fc = calibrate(
        split,
        doc,
        layers,
        budget,
        max_confirm_runs=cfg["calibration_max_confirm_runs"],
        resamples=cfg["bootstrap"]["resamples"],
        seed=cfg["bootstrap"]["seed"],
        rule_floor_separate=separate,
    )
    info.update(
        threshold=fc.threshold,
        counted="score confirmations" if separate else "total confirmations",
        offline_rate=fc.offline_rate,
        confirmed_rate=fc.confirmed_rate,
        budget_met=fc.budget_met,
        tried=fc.tried,
    )
    return {"name": name, "doc": policy_doc(doc, threshold=fc.threshold), "calibration": info}


def prepare(cfg: dict, x3: dict, art: Path, workers: int) -> dict[str, Any]:
    """Steps 1-2: everything fitted or chosen, from the development split and C3 only."""
    fit = fit_dev(cfg, x3, art)
    model = str((art / MODEL).resolve())
    systems = cfg["systems"]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {
            n: pool.submit(calibrate_system, n, systems[n], fit["launch1_doc"], model, cfg, x3)
            for n in systems
        }
        fit["systems"] = {n: futs[n].result() for n in systems}
    up = fit["systems"]["upgraded"]["doc"]
    overlay = {
        "upgrades": dict.fromkeys(upgrades.FLAGS, True),
        "l4": {"model_path": MODEL},
        "decision": {
            "calibrator": up["decision"]["calibrator"],
            "three_way": up["decision"]["three_way"],
        },
    }
    (art / OVERLAY).write_text(json.dumps(overlay, indent=1, sort_keys=True) + "\n")
    return fit


# 3. the suites ---------------------------------------------------------------------------------
def suite_outcomes(overlay: Path) -> dict[str, Any]:
    off = run_suites(ROOT, SUITES, None)
    on = run_suites(ROOT, SUITES, overlay)
    return {
        "suites": SUITES,
        "upgrades_off": off,
        "upgrades_on": {
            "passed": on["passed"],
            "failures": [
                {"test_id": t, "mechanism": MECHANISMS.get(t, "undiagnosed")}
                for t in on["failures"]
            ],
        },
        "x6_failures_now": {t: ("failed" if t in on["failures"] else "passed") for t in X6_FAILED},
    }


# 4. the one evaluation --------------------------------------------------------------------------
def evaluate_system(name: str, doc: dict, cfg: dict, x3: dict) -> dict:
    split = fresh_split(cfg, "E3")
    run = run_split(split, doc, list(x3["configs"]["full"]), record=True)
    floors = rule_floor_mask([f for _, _, f in run.inputs])
    return {
        "name": name,
        "actions": run.actions,
        "latency_ms": run.latency_ms,
        "rule_floor": floors.tolist(),
    }


def confirmation_parts(pay, actions, rule_floor, bs: dict) -> dict[str, dict[str, Any]]:
    """Benign confirmations per 1,000 benign payments, split into rule floor and score, each
    with a percentile CI from resampling benign sessions (as the scorer does for the total)."""
    sess: dict[str, list[float]] = {}
    for p, a, rf in zip(pay, actions, rule_floor, strict=True):
        if p.label != "benign":
            continue
        row = sess.setdefault(p.session.session_id, [0.0, 0.0, 0.0])
        row[0] += 1
        if a == "step_up":
            row[1 if rf else 2] += 1
    arr = np.array(list(sess.values()))
    n_pay, rf_c, sc_c = arr[:, 0], arr[:, 1], arr[:, 2]
    rng = np.random.default_rng(bs["seed"])
    idx = rng.integers(0, len(arr), size=(bs["resamples"], len(arr)))
    denom = n_pay[idx].sum(axis=1)
    out = {}
    for k, c in (("rule_floor", rf_c), ("score", sc_c), ("total", rf_c + sc_c)):
        lo, hi = _ci(c[idx].sum(axis=1) / denom * 1000.0, bs["level"])
        out[k] = {
            "value": float(c.sum() / n_pay.sum() * 1000.0),
            "ci_low": lo,
            "ci_high": hi,
            "confirmations": int(c.sum()),
            "n": int(n_pay.sum()),
            "unit": "per 1,000 benign payments",
        }
    return out


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=min(3, os.cpu_count() or 1))
    ap.add_argument("--prepare-only", action="store_true")
    args = ap.parse_args(argv)
    t0 = time.time()
    if os.environ.get(upgrades.ENV):
        raise SystemExit(f"unset {upgrades.ENV}: launch 1 must run without the overlay")
    cfg = load_config(args.config)
    if args.seed != cfg["master_seed"]:
        raise SystemExit(f"--seed {args.seed} != master_seed {cfg['master_seed']}")
    x3 = load_eval_config(ROOT / cfg["x3_config"])
    bs = cfg["bootstrap"]
    art = args.out.parent / ART
    art.mkdir(parents=True, exist_ok=True)

    prep = prepare(cfg, x3, art, args.workers)
    systems = prep["systems"]
    suites = suite_outcomes(art / OVERLAY)
    if args.prepare_only:
        print(json.dumps({"calibration": {n: s["calibration"] for n, s in systems.items()}}))
        print(json.dumps(suites, indent=1))
        return 0

    names = list(systems)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {n: pool.submit(evaluate_system, n, systems[n]["doc"], cfg, x3) for n in names}
        runs = {n: futs[n].result() for n in names}

    e3 = fresh_split(cfg, "E3")
    pay = e3.payments()
    labels = x6.labels_of(pay)
    kw = {
        "held_out": cfg["held_out_variants"],
        "resamples": bs["resamples"],
        "seed": bs["seed"],
        "level": bs["level"],
    }
    decisions = {
        n: {(p.session.session_id, p.index): a for p, a in zip(pay, r["actions"], strict=True)}
        for n, r in runs.items()
    }
    scores = {n: score(labels, decisions[n], **kw) for n in names}
    caught = {n: caught_by_type(outcomes(labels, decisions[n])) for n in names}
    sysv = {
        n: {
            **x6._system_scores(scores[n]),
            "confirmations": confirmation_parts(pay, runs[n]["actions"], runs[n]["rule_floor"], bs),
        }
        for n in names
    }
    a, b = PAIR[1], PAIR[0]
    lo, hi = bootstrap_macro(
        caught[a], caught[b], resamples=bs["resamples"], seed=bs["seed"], level=bs["level"]
    )
    d = {
        "value": scores[a]["macro_catch_rate"]["value"] - scores[b]["macro_catch_rate"]["value"],
        "ci_low": lo,
        "ci_high": hi,
        "resamples": bs["resamples"],
        "level": bs["level"],
        "direction": "upgraded - launch1",
        "method": "paired percentile bootstrap over sessions within attack type",
        "split": "E3",
    }
    amount = {
        (x.session_id, x.index): "decline"
        for x in labels
        if x.amount_cents > prep["amount_threshold"]
    }
    base = {
        "approve_all": x6._system_scores(score(labels, {}, **kw)),
        "amount_rule": {
            **x6._system_scores(score(labels, amount, **kw)),
            "threshold_cents": prep["amount_threshold"],
        },
    }
    p99 = {n: float(np.percentile(np.asarray(runs[n]["latency_ms"]), 99)) for n in PAIR}
    up = sysv["upgraded"]
    met = {
        "1_non_inferiority": d["ci_low"] >= cfg["non_inferiority_margin"],
        "2_improvement_claim": d["value"] >= cfg["improvement_min"] and d["ci_low"] > 0,
        "3a_score_friction_both": all(
            sysv[n]["confirmations"]["score"]["value"] <= cfg["score_friction_per_1000"]
            for n in PAIR
        ),
        "3b_total_friction_both": all(
            sysv[n]["confirmations"]["total"]["value"] <= cfg["total_friction_per_1000"]
            for n in PAIR
        ),
        "5_false_block_upgraded": up["false_block_rate"]["value"] <= cfg["false_block_max"],
    }
    overall_met = all(met[k] for k in met if k != "2_improvement_claim")
    if not met["1_non_inferiority"]:
        verdict = "regression"
    elif met["2_improvement_claim"]:
        verdict = "improvement"
    else:
        verdict = "no demonstrated improvement"
    fails = suites["upgrades_on"]["failures"]

    metrics: dict[str, Any] = {
        "systems": {"value": sysv, "split": "E3"},
        "macro_catch_rate_difference": d,
        "macro_catch_rate_upgraded": {**up["macro_catch_rate"], "split": "E3"},
        "macro_catch_rate_launch1": {**sysv["launch1"]["macro_catch_rate"], "split": "E3"},
        "p99_latency_ms_upgraded": {
            "value": round(p99["upgraded"], 4),
            "unit": "ms",
            "volatile": True,
            "n": len(runs["upgraded"]["latency_ms"]),
        },
        "p99_latency_ms_launch1": {
            "value": round(p99["launch1"], 4),
            "unit": "ms",
            "volatile": True,
            "n": len(runs["launch1"]["latency_ms"]),
        },
        # criterion 4 depends on wall-clock time, so it is volatile and outside the results hash;
        # the overall verdict below leaves it out for the same reason and the test checks it
        "latency_criterion": {
            "value": {"4_p99_under_50ms_upgraded": p99["upgraded"] < cfg["p99_latency_ms_max"]},
            "volatile": True,
        },
        "preregistered_criteria": {"value": met},
        "overall": {
            "value": "met" if overall_met else "missed",
            "rule": "criteria 1, 3a, 3b and 5 (criterion 4, latency, is reported separately as "
            "volatile); criterion 2 decides only whether an improvement is claimed",
        },
        "verdict": {"value": verdict},
        "enable_upgrades_by_default": {
            "value": met["1_non_inferiority"] and overall_met and not fails,
            "rule": "on only if non-inferiority holds, the overall verdict is met and no X2/X3 "
            "test fails with the upgrades on",
        },
        "x2_x3_suites": {"value": suites},
        "baselines": {"value": base, "split": "E3"},
        "calibration": {"value": {n: systems[n]["calibration"] for n in names}, "split": "C3"},
        "launch1_l4_fit": {"value": prep["launch1_l4_fit"], "split": "dev"},
        "upgraded_fit": {
            "value": {
                "behavior": {**prep["xgboost"], "split": "dev", "model": "xgboost"},
                "decision": {**systems["upgraded"]["calibration"]["decision"], "split": "C3"},
                "intent": {"rule": "fraudlab.explain.verifier.number_matches", "fitted": False},
            }
        },
        "policies": {"value": {n: systems[n]["doc"] for n in names}},
        "artifacts": {"value": {OVERLAY: _sha(art / OVERLAY), MODEL: _sha(art / MODEL)}},
        "splits": {
            "value": {"C3": manifest_entry(fresh_split(cfg, "C3")), "E3": manifest_entry(e3)}
        },
    }
    env = build_envelope(
        task="x6b-upgrades-e3",
        experiment="x6b_upgrades_e3",
        seed=args.seed,
        config={"x6b": cfg, "x3": x3},
        data_paths=[
            args.config,
            ROOT / cfg["x3_config"],
            ROOT / x3["sim_config"],
            ROOT / x3["policy"],
            ROOT / cfg["manifest"],
            ROOT / cfg["behavior"]["source"],
            ROOT / cfg["decision"]["source"],
            ROOT / cfg["intent"]["source"],
        ],
        metrics=metrics,
        preregistration=PREREG,
        limitations=[
            "Same simulator and attack families as launch 1 and X6: any difference is relative "
            "to this benchmark only.",
            "The 30% base rate is the simulator's session attack rate, not a measured real-world "
            "rate.",
            "The fixes were chosen from X6's E2 run; E3 is fresh, but the hypothesis is not "
            "independent of X6.",
            "Latency is in-process on one laptop shared with other workers.",
        ],
        runtime_seconds=time.time() - t0,
    )
    write_results(args.out, env)
    print(
        f"x6b: upgraded {up['macro_catch_rate']['value']:.4f} vs launch1 "
        f"{sysv['launch1']['macro_catch_rate']['value']:.4f}, diff {d['value']:+.4f} "
        f"[{d['ci_low']:+.4f}, {d['ci_high']:+.4f}] verdict={verdict} overall="
        f"{'met' if overall_met else 'missed'} met={met} p99 {p99['upgraded']:.3f} ms -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
