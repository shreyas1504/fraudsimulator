"""X6: the lab's upgrades in AgentGuard versus launch 1, on a fresh evaluation split.

    python experiments/x6_upgrades.py --seed 42

Protocol (docs/preregistration/x6-upgrades.md, constants in configs/agentguard/x6.yaml):
1. dev only (X3's development split, unchanged): refit launch 1's logistic L4 exactly as X3 did,
   and fit the M3 winner (XGBoost, M3's selected configuration) on the same rows;
2. C2 only (fresh calibration split, seed >= 9000): for systems with the decision upgrade, fit
   the isotonic calibrator on the recorded firewall probabilities and pick M4's three-way rule
   (cheaper of the expected-cost rule and the best cut-off pair); then, for every system, X3's
   friction calibration (lowest step-up threshold within 2 confirmations per 1,000 benign);
3. E2 once (fresh evaluation split, seed >= 9000, variants 4-5 held out of everything before):
   every system, plus the approve-all and amount-rule baselines; paired bootstrap of the
   macro catch-rate difference (upgraded - launch1);
4. run the X2 and X3 test suites with the upgrades off and on (card acceptance 1, amended by
   REQ-11) and record every failure with the upgrades on, by test id and diagnosed mechanism;
5. write results/agentguard/x6_upgrades.json and, next to it, x6_upgrades/ with the fitted
   XGBoost model and the overlay that switches every upgrade on (AGENTGUARD_UPGRADES).
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import re
import subprocess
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
from agentguard.bench.evaluate import calibrate, fit_l4, policy_doc, run_split  # noqa: E402
from agentguard.bench.generate import (  # noqa: E402
    BenchSplit,
    SplitSpec,
    build,
    generate_split,
    load_eval_config,
)
from agentguard.bench.score import (  # noqa: E402
    PaymentLabel,
    bootstrap_macro,
    caught_by_type,
    outcomes,
    score,
)
from agentguard.decision import InterpCalibrator  # noqa: E402
from agentguard.layers.l2_policy import load_policy  # noqa: E402
from agentguard.layers.l4_behavior import XGBoostBehaviorModel  # noqa: E402
from contracts.policy import CostConfig  # noqa: E402
from contracts.results import build_envelope, write_results  # noqa: E402

PREREG = "docs/preregistration/x6-upgrades.md"
CONFIG = ROOT / "configs" / "agentguard" / "x6.yaml"
OUT = ROOT / "results" / "agentguard" / "x6_upgrades.json"
ART = "x6_upgrades"  # folder next to --out
MODEL = "l4_xgboost.json"
OVERLAY = "upgrades.json"
PAIR = ("launch1", "upgraded")
NEVER = 2.0  # a cut-off above every probability: "never" (JSON has no infinity)
SUITES = [
    "tests/agentguard/x2_firewall",
    "tests/agentguard/x2b_intent_v2",
    "tests/agentguard/x3_eval",
]
# Why each X2/X3 test fails with every upgrade on. Diagnosed on C2 and the tests themselves, never
# on E2 (lab notebook x6). A failure not listed here is recorded as "undiagnosed", which the
# results test refuses: a new failure must be looked at before the results can pass.
MECHANISMS = {
    "tests/agentguard/x2_firewall/test_l4_behavior.py::"
    "test_default_model_scores_new_device_abroad_above_a_familiar_session": (
        "The dev-fitted XGBoost L4 is not monotone in the risk features: it scores a new-device, "
        "abroad, new-agent payment below a familiar one, because the development split's attacks "
        "do not teach that ordering."
    ),
    "tests/agentguard/x2_firewall/test_latency_and_sdk.py::"
    "test_sdk_example_in_the_package_docstring_runs": (
        "The calibrated three-way decision never approves at threshold 0: the isotonic calibrator "
        "was fitted on all C2 payments, 77% of them fraud, so its probabilities carry the "
        "benchmark base rate, not a deployment one."
    ),
    "tests/agentguard/x2_firewall/test_state_store.py::"
    "test_firewall_decisions_are_identical_on_both_stores": (
        "The test needs all three actions, and the calibrated three-way decision never approves: "
        "the isotonic calibrator was fitted on C2 payments that are 77% fraud (benchmark base "
        "rate, not a deployment one)."
    ),
}
_RESULT_LINE = re.compile(r"^(FAILED|ERROR) (\S+)")


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    return yaml.safe_load(path.read_text())


def fresh_split(cfg: dict[str, Any], name: str) -> BenchSplit:
    s = cfg["splits"][name]
    spec = SplitSpec(name, int(s["benign"]), int(s["attacks_per_type"]), tuple(s["variants"]))
    return generate_split(spec, cfg["master_seed"], seed=int(s["seed"]))


def labels_of(payments) -> list[PaymentLabel]:
    return [
        PaymentLabel(
            p.session.session_id,
            p.index,
            p.label,
            p.session.attack_type,
            p.session.variant,
            int(p.submission.cart.cart.total_cents),
        )
        for p in payments
    ]


def _cost(doc: dict[str, Any]) -> CostConfig:
    c = doc["cost"]
    return CostConfig(
        c["review_cost"],
        c["friction_cost"],
        c["decline_cost"],
        c["step_up_catch_rate"],
        c.get("currency", "USD"),
    )


def _finite(t: float | None) -> float | None:
    return None if t is None else (NEVER if not math.isfinite(t) else float(t))


def _json_safe(v: Any) -> Any:
    if isinstance(v, float):
        return _finite(v)
    if isinstance(v, list | tuple):
        return [_json_safe(x) for x in v]
    return v


# 1. dev ---------------------------------------------------------------------------------------
def fit_dev(cfg: dict, x3: dict, art: Path) -> dict[str, Any]:
    """Launch 1's L4 refit (as X3) and the XGBoost L4, both on X3's development split only."""
    dev = build(x3, ("dev",))["dev"]
    pay = dev.payments()
    base = load_policy(ROOT / x3["policy"])
    run = run_split(dev, base, list(x3["configs"]["full"]), features=True)
    X = [f for _, f in run.features]
    y = [int(pay[k].label == "fraud") for k, _ in run.features]
    logistic = fit_l4(X, y)
    weights, bias = logistic.weights(), float(logistic.intercept_)
    xgb = XGBoostBehaviorModel.fit_new(X, y, seed=int(cfg["behavior"]["seed"]))
    xgb.save(art / MODEL)
    benign = [p.submission.cart.cart.total_cents for p in pay if p.label == "benign"]
    return {
        "launch1_doc": policy_doc(base, l4_weights=weights, l4_bias=bias),
        "launch1_l4_fit": {"weights": weights, "bias": bias},
        "xgboost": {"params": xgb.params, "seed": xgb.seed, "n": len(y), "n_fraud": int(sum(y))},
        "amount_threshold": int(np.percentile(benign, x3["amount_rule_percentile"])),
    }


# 2. C2 (one worker per system) ------------------------------------------------------------------
def calibrate_system(name: str, flags: dict, doc: dict, model: str, cfg: dict, x3: dict) -> dict:
    """Fit the decision upgrade (if on) and the friction threshold on C2; nothing else is seen."""
    split = fresh_split(cfg, "C2")
    layers = list(x3["configs"]["full"])
    doc = copy.deepcopy(doc)
    doc["upgrades"] = {f: bool(flags[f]) for f in upgrades.FLAGS}
    if flags["behavior"]:
        doc["l4"]["model_path"] = model
    info: dict[str, Any] = {"split": "C2", "flags": doc["upgrades"]}
    if flags["decision"]:
        doc["upgrades"]["decision"] = False  # record the firewall's probabilities first
        rec = run_split(split, policy_doc(doc, threshold=0.0), layers, record=True)
        pay = split.payments()
        p = np.array([x[0] for x in rec.inputs])
        amount = np.array([x[1] for x in rec.inputs]) / 100.0
        y = np.array([int(x.label == "fraud") for x in pay])
        from fraudlab.decision.policy import best_single_threshold, search_three_way
        from fraudlab.models.calibrate import IsotonicCalibrator

        cal = InterpCalibrator.from_isotonic(IsotonicCalibrator().fit(p, y))
        q = cal.transform(p)
        single, _ = best_single_threshold(y, q, amount, _cost(doc))
        lab, search = search_three_way(y, q, amount, _cost(doc), single)
        doc["upgrades"]["decision"] = True
        doc["decision"]["calibrator"] = cal.to_dict()
        doc["decision"]["three_way"] = {
            "mode": lab.mode,
            "t_step": _finite(lab.t_step),
            "t_decline": _finite(lab.t_decline),
        }
        info["decision"] = {
            "calibrator": "isotonic",
            "knots": len(cal.x),
            "n": len(y),
            "n_fraud": int(y.sum()),
            "single_threshold": _finite(single),
            "search": {k: _json_safe(v) for k, v in search.items()},
            "chosen": lab.mode,
        }
    fc = calibrate(
        split,
        doc,
        layers,
        cfg["friction_budget_per_1000"],
        max_confirm_runs=cfg["calibration_max_confirm_runs"],
        resamples=cfg["bootstrap"]["resamples"],
        seed=cfg["bootstrap"]["seed"],
    )
    info.update(
        threshold=fc.threshold,
        offline_rate=fc.offline_rate,
        confirmed_rate=fc.confirmed_rate,
        budget_met=fc.budget_met,
        tried=fc.tried,
    )
    return {"name": name, "doc": policy_doc(doc, threshold=fc.threshold), "calibration": info}


def prepare(cfg: dict, x3: dict, art: Path, workers: int) -> dict[str, Any]:
    """Steps 1-2: everything fitted or chosen, from the development split and C2 only."""
    fit = fit_dev(cfg, x3, art)
    model = str((art / MODEL).resolve())
    systems = cfg["systems"]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {
            n: pool.submit(calibrate_system, n, systems[n], fit["launch1_doc"], model, cfg, x3)
            for n in systems
        }
        fit["systems"] = {n: futs[n].result() for n in systems}
    return fit


# 3. the one evaluation --------------------------------------------------------------------------
def evaluate_system(name: str, doc: dict, cfg: dict, x3: dict) -> dict:
    split = fresh_split(cfg, "E2")
    run = run_split(split, doc, list(x3["configs"]["full"]))
    return {"name": name, "actions": run.actions, "latency_ms": run.latency_ms}


def _system_scores(s: dict) -> dict:
    keep = ("macro_catch_rate", "confirmations_per_1000", "false_block_rate", "per_attack")
    return {k: s[k] for k in keep}


def run_suites(root: Path, suites: list[str], overlay: Path | None) -> dict[str, Any]:
    """Run pytest on `suites` (relative to `root`), with every upgrade on when `overlay` is given
    and with no overlay otherwise. Returns the number passed and the sorted failing test ids
    (collection errors count as failures)."""
    env = {k: v for k, v in os.environ.items() if k != upgrades.ENV}
    if overlay is not None:
        env[upgrades.ENV] = str(overlay)
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider", *suites],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    lines = r.stdout.splitlines()
    failures = sorted({m.group(2) for line in lines if (m := _RESULT_LINE.match(line))})
    summary = next(
        (line for line in reversed(lines) if re.search(r"\d+ (passed|failed)", line)), ""
    )
    passed = re.search(r"(\d+) passed", summary)
    if r.returncode not in (0, 1) or (r.returncode == 1 and not failures):
        raise RuntimeError(f"pytest exited {r.returncode} on {suites}:\n{r.stdout[-2000:]}")
    return {"passed": int(passed.group(1)) if passed else 0, "failures": failures}


def suite_outcomes(overlay: Path) -> dict[str, Any]:
    """Card acceptance 1 (REQ-11): the X2 and X3 suites with the upgrades off and on."""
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
    }


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=min(5, os.cpu_count() or 1))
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
    up_doc = systems["upgraded"]["doc"]
    overlay = {
        "upgrades": dict.fromkeys(upgrades.FLAGS, True),
        "l4": {"model_path": MODEL},
        "decision": {
            "calibrator": up_doc["decision"]["calibrator"],
            "three_way": up_doc["decision"]["three_way"],
        },
    }
    (art / OVERLAY).write_text(json.dumps(overlay, indent=1, sort_keys=True) + "\n")

    suites = suite_outcomes(art / OVERLAY)

    names = list(systems)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {n: pool.submit(evaluate_system, n, systems[n]["doc"], cfg, x3) for n in names}
        runs = {n: futs[n].result() for n in names}

    pay = fresh_split(cfg, "E2").payments()
    labels = labels_of(pay)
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

    def diff(a: str, b: str) -> dict:
        lo, hi = bootstrap_macro(
            caught[a], caught[b], resamples=bs["resamples"], seed=bs["seed"], level=bs["level"]
        )
        v = scores[a]["macro_catch_rate"]["value"] - scores[b]["macro_catch_rate"]["value"]
        return {"value": v, "ci_low": lo, "ci_high": hi}

    d = {
        **diff("upgraded", "launch1"),
        "resamples": bs["resamples"],
        "level": bs["level"],
        "direction": "upgraded - launch1",
        "method": "paired percentile bootstrap over sessions within attack type",
        "split": "E2",
    }
    amount = {
        (x.session_id, x.index): "decline"
        for x in labels
        if x.amount_cents > prep["amount_threshold"]
    }
    base = {
        "approve_all": _system_scores(score(labels, {}, **kw)),
        "amount_rule": {
            **_system_scores(score(labels, amount, **kw)),
            "threshold_cents": prep["amount_threshold"],
        },
    }
    lat = {n: np.asarray(runs[n]["latency_ms"]) for n in PAIR}
    p99 = {n: float(np.percentile(lat[n], 99)) for n in PAIR}
    sysv = {n: _system_scores(scores[n]) for n in PAIR}
    up, l1 = sysv["upgraded"], sysv["launch1"]
    met = {
        "non_inferiority": d["ci_low"] >= cfg["non_inferiority_margin"],
        "improvement_claim": d["value"] >= cfg["improvement_min"] and d["ci_low"] > 0,
        "friction_both": all(
            sysv[n]["confirmations_per_1000"]["value"] <= cfg["friction_budget_per_1000"]
            for n in PAIR
        ),
        "false_block_upgraded": up["false_block_rate"]["value"] <= cfg["false_block_max"],
    }
    if not met["non_inferiority"]:
        verdict = "regression"
    elif met["improvement_claim"]:
        verdict = "improvement"
    else:
        verdict = "no demonstrated improvement"
    exploratory = {
        n: {**_system_scores(scores[n]), "difference_vs_launch1": diff(n, "launch1")}
        for n in names
        if n not in PAIR
    }

    metrics: dict[str, Any] = {
        "systems": {"value": sysv, "split": "E2"},
        "macro_catch_rate_difference": d,
        "macro_catch_rate_upgraded": {**up["macro_catch_rate"], "split": "E2"},
        "macro_catch_rate_launch1": {**l1["macro_catch_rate"], "split": "E2"},
        "confirmations_per_1000_upgraded": up["confirmations_per_1000"],
        "false_block_rate_upgraded": up["false_block_rate"],
        "p99_latency_ms_upgraded": {
            "value": round(p99["upgraded"], 4),
            "unit": "ms",
            "volatile": True,
            "n": len(lat["upgraded"]),
        },
        "p99_latency_ms_launch1": {
            "value": round(p99["launch1"], 4),
            "unit": "ms",
            "volatile": True,
            "n": len(lat["launch1"]),
        },
        "preregistered_thresholds_met": {"value": met},
        "verdict": {"value": verdict},
        "enable_upgrades_by_default": {
            "value": met["non_inferiority"] and not suites["upgrades_on"]["failures"],
            "rule": "pre-registration: upgrades stay off by default if non-inferiority fails; "
            "card acceptance 1 (REQ-11): and while any X2/X3 test fails with them on",
        },
        "x2_x3_suites": {"value": suites},
        "baselines": {"value": base, "split": "E2"},
        "exploratory_single_upgrades": {"value": exploratory, "split": "E2", "exploratory": True},
        "calibration": {
            "value": {n: systems[n]["calibration"] for n in names},
            "split": "C2",
        },
        "launch1_l4_fit": {"value": prep["launch1_l4_fit"], "split": "dev"},
        "upgraded_fit": {
            "value": {
                "behavior": {**prep["xgboost"], "split": "dev", "model": "xgboost"},
                "decision": {
                    **systems["upgraded"]["calibration"].get("decision", {}),
                    "split": "C2",
                },
                "intent": {"rule": "fraudlab.explain.verifier.number_matches", "fitted": False},
            }
        },
        "policies": {"value": {n: systems[n]["doc"] for n in PAIR}},
        "artifacts": {"value": {OVERLAY: _sha(art / OVERLAY), MODEL: _sha(art / MODEL)}},
        "splits": {
            "value": {
                "C2": cfg["splits"]["C2"],
                "E2": {**cfg["splits"]["E2"], "payments": len(pay)},
            }
        },
    }
    metrics["latency_thresholds_met"] = {
        "value": {"p99_under_50ms_upgraded": p99["upgraded"] < cfg["p99_latency_ms_max"]},
        "volatile": True,
    }

    env = build_envelope(
        task="x6-upgrades",
        experiment="x6_upgrades",
        seed=args.seed,
        config={"x6": cfg, "x3": x3},
        data_paths=[
            args.config,
            ROOT / cfg["x3_config"],
            ROOT / x3["sim_config"],
            ROOT / x3["policy"],
            ROOT / cfg["behavior"]["source"],
            ROOT / cfg["decision"]["source"],
            ROOT / cfg["intent"]["source"],
        ],
        metrics=metrics,
        preregistration=PREREG,
        limitations=[
            "Same simulator and attack families as launch 1: the comparison is relative to this "
            "benchmark only.",
            "The lab components were developed on the lab's card-transaction simulator, not on "
            "agent sessions; only the L4 model is refitted here (on X3's development split).",
            "The isotonic calibrator, the three-way rule and the friction threshold are all chosen "
            "on C2; E2 is used once.",
            "Latency is in-process on one laptop shared with other workers.",
        ],
        runtime_seconds=time.time() - t0,
    )
    write_results(args.out, env)
    print(
        f"x6_upgrades: upgraded {up['macro_catch_rate']['value']:.4f} vs launch1 "
        f"{l1['macro_catch_rate']['value']:.4f}, diff {d['value']:+.4f} "
        f"[{d['ci_low']:+.4f}, {d['ci_high']:+.4f}] verdict={verdict} met={met} "
        f"p99 {p99['upgraded']:.3f} ms -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
