"""X3: search-based adaptive attacker against the calibrated firewall, before and after hardening.

    python experiments/x3_adaptive.py --seed 42      (after experiments/x3_eval.py)

Protocol (docs/preregistration/x3-eval.md, Method 5; constants in configs/agentguard/eval.yaml):
- the firewall is the full configuration exactly as x3_eval calibrated it (L4 fitted on dev,
  step-up threshold from the calibration split), read from results/agentguard/x3_eval.json;
- two fresh simulated worlds: ``adaptive-dev`` (the only place hardening may learn from) and
  ``adaptive-eval`` (where the reported curves are measured); each firewall is first warmed on
  the world's benign history, and every episode starts from that warmed state;
- per attack type, ``episodes_per_type`` goals; random search over the attack's declared
  parameter space with a budget of up to 1,000 firewall queries; the evasion rate at budget B
  is the share of goals achieved within B queries (non-decreasing in B by construction);
- hardening, from dev evasions only: enable each shipped-but-disabled policy rule that fires on
  at least half of them, refit L4 on the dev split plus the evasions, and re-calibrate the
  threshold on the calibration split (the friction budget must still hold).
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.bench.evaluate import (  # noqa: E402
    build_firewall,
    calibrate,
    policy_doc,
    run_payments,
    run_split,
)
from agentguard.bench.figures import render  # noqa: E402
from agentguard.bench.generate import (  # noqa: E402
    EVAL_CONFIG_PATH,
    BenchSplit,
    SplitSpec,
    build,
    load_eval_config,
    split_seed,
)
from agentguard.bench.harden import (  # noqa: E402
    check_context,
    refit_with_evasions,
    rule_shares,
)
from agentguard.decision_log import DecisionLog  # noqa: E402
from agentguard.layers.l2_policy import load_policy  # noqa: E402
from agentguard.layers.l4_behavior import FEATURES  # noqa: E402
from agentguard.sim import Simulator, load_config  # noqa: E402
from agentguard.sim.attacks.adaptive import evasion_curve, run_episode  # noqa: E402
from contracts.events import ATTACK_TYPES  # noqa: E402
from contracts.results import build_envelope, results_hash, write_results  # noqa: E402

PREREG = "docs/preregistration/x3-eval.md"
EVAL_RESULTS = ROOT / "results" / "agentguard" / "x3_eval.json"
OUT = ROOT / "results" / "agentguard" / "x3_adaptive.json"


def _attack_type(world: str, kind: str, doc: dict, cfg: dict, keep_evasions: bool) -> dict:
    """Worker: warm a firewall on one world's benign history, then run every episode."""
    a = cfg["adaptive"]
    seed = split_seed(int(cfg["master_seed"]), world)
    sim_cfg = load_config(ROOT / cfg["sim_config"])
    sim = Simulator(sim_cfg, seed=seed)
    warm = BenchSplit(SplitSpec(world, a["warmup_benign_sessions"], 0, (1,)), seed, sim)
    warm.sessions = sim.generate(a["warmup_benign_sessions"], benign_only=True)
    fw = build_firewall(doc, cfg["configs"]["full"], warm)
    run_payments(fw, warm.payments())
    snapshot, clock = copy.deepcopy(fw.state), sim.clock

    l4 = next(x for x in fw.layers if x.name == "L4")
    inner, last = l4.features, {}

    def capture(ctx, state):
        f = inner(ctx, state)
        last["f"] = [float(f[k]) for k in FEATURES]
        return f

    l4.features = capture
    budget = max(a["budgets"])
    firsts, evasions = [], []
    for e in range(a["episodes_per_type"]):
        fw.state, fw.log, sim.clock = copy.deepcopy(snapshot), DecisionLog(), clock
        rng = random.Random(f"adaptive/{world}/{kind}/{e}")
        ep = run_episode(fw, sim, kind, sim_cfg.attacks[kind], budget, rng)
        firsts.append(ep.first_success)
        if ep.success is not None and keep_evasions:
            s, sub = ep.success["session"], ep.success["submission"]
            evasions.append(
                {
                    "intent": s.intent,
                    "cart": sub.cart,
                    "context": ep.success["context"],
                    "features": last["f"],
                }
            )
    return {"world": world, "kind": kind, "first_success": firsts, "evasions": evasions}


def _curves(results: list[dict], budgets: list[int]) -> dict[str, dict[str, float]]:
    from agentguard.sim.attacks.adaptive import Episode

    out = {}
    for r in results:
        eps = [Episode(r["kind"], f, 0, 0) for f in r["first_success"]]
        out[r["kind"]] = {str(b): v for b, v in evasion_curve(eps, budgets).items()}
    return out


def _sweep(pool, world: str, doc: dict, cfg: dict, keep: bool) -> list[dict]:
    futs = [pool.submit(_attack_type, world, k, doc, cfg, keep) for k in ATTACK_TYPES]
    return [f.result() for f in futs]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", type=Path, default=EVAL_CONFIG_PATH)
    ap.add_argument("--eval-results", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=min(7, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    t0 = time.time()
    cfg = load_eval_config(args.config)
    if args.seed != cfg["master_seed"]:
        raise SystemExit(f"--seed {args.seed} != master_seed {cfg['master_seed']} in {args.config}")
    a = cfg["adaptive"]
    budgets = list(a["budgets"])
    eval_path = args.eval_results or args.out.parent / "x3_eval.json"
    ev = json.loads(eval_path.read_text())
    doc = ev["metrics"]["policy_full"]["value"]
    full = list(cfg["configs"]["full"])

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        dev_before = _sweep(pool, "adaptive-dev", doc, cfg, True)
        eval_before = _sweep(pool, "adaptive-eval", doc, cfg, False)

        # hardening: dev evasions only, then re-calibration on the calibration split
        evasions = [x for r in dev_before for x in r["evasions"]]
        ctxs = [check_context(x["intent"], x["cart"], x["context"]) for x in evasions]
        shares = rule_shares(doc, ctxs)
        enable = [r for r, s in shares.items() if s >= a["hardening_rule_min_share"]]
        splits = build(cfg, ("dev", "cal"))
        dev_pay = splits["dev"].payments()
        base = load_policy(ROOT / cfg["policy"])
        dev_run = run_split(splits["dev"], base, full, features=True)
        y = [int(dev_pay[k].label == "fraud") for k, _ in dev_run.features]
        model = refit_with_evasions(
            [f for _, f in dev_run.features], y, [x["features"] for x in evasions]
        )
        hardened = policy_doc(
            doc, l4_weights=model.weights(), l4_bias=float(model.intercept_), enable_rules=enable
        )
        bs = cfg["bootstrap"]
        cal = calibrate(
            splits["cal"],
            hardened,
            full,
            cfg["friction_budget_per_1000"],
            max_confirm_runs=cfg["calibration_max_confirm_runs"],
            resamples=bs["resamples"],
            seed=bs["seed"],
        )
        hardened = policy_doc(hardened, threshold=cal.threshold)
        eval_after = _sweep(pool, "adaptive-eval", hardened, cfg, False)

    before, after = _curves(eval_before, budgets), _curves(eval_after, budgets)
    dev_curve = _curves(dev_before, budgets)
    top = str(max(budgets))
    gain = {}
    for t in ATTACK_TYPES:
        b, x = before[t][top], after[t][top]
        gain[t] = None if b <= a["hardening_min_evasion"] else (b - x >= a["hardening_gain_min"])
    monotone = all(
        [c[str(b)] for b in budgets] == sorted(c[str(b)] for b in budgets)
        for curves in (before, after, dev_curve)
        for c in curves.values()
    )
    applicable = [v for v in gain.values() if v is not None]
    n_eps = a["episodes_per_type"]

    def macro_at_top(curves):
        return sum(curves[t][top] for t in ATTACK_TYPES) / len(ATTACK_TYPES)

    metrics = {
        "evasion_rate_unhardened_max_budget": {
            "value": macro_at_top(before),
            "budget": int(top),
            "definition": "mean over the 7 attack types of the evasion rate at the largest budget",
            "n": n_eps * len(ATTACK_TYPES),
        },
        "evasion_rate_hardened_max_budget": {
            "value": macro_at_top(after),
            "budget": int(top),
            "definition": "mean over the 7 attack types of the evasion rate at the largest budget",
            "n": n_eps * len(ATTACK_TYPES),
        },
        "budgets": {"value": budgets},
        "evasion_before": {"value": before, "n": n_eps, "world": "adaptive-eval"},
        "evasion_after": {"value": after, "n": n_eps, "world": "adaptive-eval"},
        "evasion_dev_before": {"value": dev_curve, "n": n_eps, "world": "adaptive-dev"},
        "hardening": {
            "value": {
                "dev_evasions": len(evasions),
                "rule_shares": shares,
                "rules_enabled": enable,
                "l4_weights": model.weights(),
                "l4_bias": float(model.intercept_),
                "threshold": cal.threshold,
                "calibration": {
                    "offline_rate": cal.offline_rate,
                    "confirmed_rate": cal.confirmed_rate,
                    "budget_met": cal.budget_met,
                    "tried": cal.tried,
                },
            },
            "split": "adaptive-dev",
            "calibrated_on": "cal",
        },
        "source_eval": {"value": results_hash(ev), "file": str(eval_path.name)},
        "llm_variant": {"value": "not run (optional; off in configs/agentguard/eval.yaml)"},
        "adaptive_config": {"value": a},
        "policy_after": {"value": hardened},
        "preregistered_thresholds_met": {
            "value": {
                "non_decreasing": monotone,
                "hardening_gain": gain,
                "hardening": all(applicable) if applicable else None,
            }
        },
    }
    env = build_envelope(
        task="x3-eval",
        experiment="x3_adaptive",
        seed=args.seed,
        config={
            "adaptive": a,
            "eval_results_hash": results_hash(ev),
            "policy_before": doc,
            "policy_after": hardened,
        },
        # the source x3_eval run is identified by its determinism hash (metric source_eval),
        # not by its bytes, which carry wall-clock latency and so differ between runs
        data_paths=[ROOT / cfg["sim_config"], args.config, ROOT / cfg["policy"]],
        metrics=metrics,
        preregistration=PREREG,
        limitations=[
            "Random search over a bounded, declared parameter space: not a proof of robustness "
            "against a creative human attacker.",
            f"{n_eps} goals per attack type: each evasion rate moves in steps of 1/{n_eps}.",
            "Every episode starts from the same warmed firewall state, so an attacker cannot "
            "learn across goals.",
        ],
        runtime_seconds=time.time() - t0,
    )
    write_results(args.out, env)
    figs = args.out.parent / "figures"
    render(eval_path, args.out, figs / "x3_heatmap.svg", figs / "x3_evasion.svg")
    print(
        f"x3_adaptive: before@{top} "
        + ", ".join(f"{t}={before[t][top]:.2f}" for t in ATTACK_TYPES)
        + f" | after@{top} "
        + ", ".join(f"{t}={after[t][top]:.2f}" for t in ATTACK_TYPES)
        + f" | enabled={enable} met={metrics['preregistered_thresholds_met']['value']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
