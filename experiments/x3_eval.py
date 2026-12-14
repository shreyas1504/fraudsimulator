"""X3: pre-registered evaluation of the AgentGuard firewall on AgentPay-Bench.

    python experiments/x3_eval.py --seed 42

Protocol (docs/preregistration/x3-eval.md, constants in configs/agentguard/eval.yaml):
1. generate the dev / cal / eval splits (disjoint seeded worlds; variants 4-5 only in eval);
2. fit L4 on the development split only (balanced logistic regression on the payments L4
   scores in the full firewall); set the amount-rule baseline from dev benign amounts;
3. for each configuration (full, each single layer, L1+L2+L3) choose the step-up threshold on
   the calibration split only: the lowest one within 2 benign confirmations per 1,000;
4. evaluate each configuration once on the evaluation split, plus the baselines (approve-all,
   amount rule, random step-up at the full firewall's confirmation rate);
5. write results/agentguard/x3_eval.json, the full firewall's eval decisions (so the scoring
   script can reproduce the published numbers) and the bench manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.bench.evaluate import (  # noqa: E402
    calibrate,
    fit_l4,
    policy_doc,
    run_split,
)
from agentguard.bench.figures import render  # noqa: E402
from agentguard.bench.generate import (  # noqa: E402
    EVAL_CONFIG_PATH,
    build,
    load_eval_config,
    manifest,
)
from agentguard.bench.score import (  # noqa: E402
    PaymentLabel,
    bootstrap_macro,
    caught_by_type,
    outcomes,
    score,
    write_decisions,
)
from agentguard.layers.l2_policy import load_policy  # noqa: E402
from contracts.events import ATTACK_TYPES  # noqa: E402
from contracts.results import build_envelope, write_results  # noqa: E402

PREREG = "docs/preregistration/x3-eval.md"
OUT = ROOT / "results" / "agentguard" / "x3_eval.json"
DECISIONS = "x3_eval_decisions_full.jsonl.gz"  # next to --out
MANIFEST = "agentpay_bench_manifest.json"  # next to --out
SINGLE = ("L1", "L2", "L3", "L4")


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


def _calibrate_and_evaluate(name: str, layers: list[str], doc: dict, cfg: dict) -> dict:
    """Worker: calibrate one configuration on cal, then run it once on eval."""
    splits = build(cfg, ("cal", "eval"))
    bs = cfg["bootstrap"]
    cal = calibrate(
        splits["cal"],
        doc,
        layers,
        cfg["friction_budget_per_1000"],
        max_confirm_runs=cfg["calibration_max_confirm_runs"],
        resamples=bs["resamples"],
        seed=bs["seed"],
    )
    run = run_split(splits["eval"], policy_doc(doc, threshold=cal.threshold), layers)
    return {
        "name": name,
        "calibration": {
            "threshold": cal.threshold,
            "offline_rate": cal.offline_rate,
            "confirmed_rate": cal.confirmed_rate,
            "budget_met": cal.budget_met,
            "tried": cal.tried,
        },
        "actions": run.actions,
        "latency_ms": run.latency_ms if name == "full" else [],
    }


def _hash_unit(*parts: object) -> float:
    h = hashlib.sha256("/".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def baselines(labels, amount_threshold: int, step_up_rate: float, seed: int) -> dict[str, dict]:
    """Decisions of the named baselines (no firewall involved)."""
    amount = {
        (x.session_id, x.index): "decline" for x in labels if x.amount_cents > amount_threshold
    }
    rnd = {
        (x.session_id, x.index): "step_up"
        for x in labels
        if _hash_unit("random-step-up", seed, x.session_id, x.index) < step_up_rate
    }
    return {"approve_all": {}, "amount_rule": amount, "random_step_up": rnd}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", type=Path, default=EVAL_CONFIG_PATH)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--workers", type=int, default=min(6, os.cpu_count() or 1))
    args = ap.parse_args(argv)
    t0 = time.time()
    cfg = load_eval_config(args.config)
    if args.seed != cfg["master_seed"]:
        raise SystemExit(f"--seed {args.seed} != master_seed {cfg['master_seed']} in {args.config}")
    bs = cfg["bootstrap"]
    out_dir = args.out.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path, decisions_path = out_dir / MANIFEST, out_dir / DECISIONS
    base = load_policy(ROOT / cfg["policy"])
    full_layers = list(cfg["configs"]["full"])

    # 1. splits and manifest
    built = build(cfg)
    man = manifest(cfg, built)
    manifest_path.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")

    # 2. dev only: L4 fit and the amount-rule baseline
    dev = built["dev"]
    dev_pay = dev.payments()
    dev_run = run_split(dev, base, full_layers, features=True)
    y = [int(dev_pay[k].label == "fraud") for k, _ in dev_run.features]
    model = fit_l4([f for _, f in dev_run.features], y)
    weights, bias = model.weights(), float(model.intercept_)
    doc = policy_doc(base, l4_weights=weights, l4_bias=bias)
    dev_benign = [p.submission.cart.cart.total_cents for p in dev_pay if p.label == "benign"]
    amount_threshold = int(np.percentile(dev_benign, cfg["amount_rule_percentile"]))

    # 3-4. calibrate on cal, evaluate on eval (one worker per configuration)
    names = list(cfg["configs"])
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            n: pool.submit(_calibrate_and_evaluate, n, list(cfg["configs"][n]), doc, cfg)
            for n in names
        }
        runs = {n: futures[n].result() for n in names}

    ev = built["eval"]
    pay = ev.payments()
    labels = labels_of(pay)
    held = cfg["held_out_variants"]
    kw = {"held_out": held, "resamples": bs["resamples"], "seed": bs["seed"], "level": bs["level"]}
    decisions = {
        n: {(p.session.session_id, p.index): a for p, a in zip(pay, r["actions"], strict=True)}
        for n, r in runs.items()
    }
    scores = {n: score(labels, decisions[n], **kw) for n in names}
    full = scores["full"]
    rate = full["confirmations_per_1000"]["value"] / 1000.0
    base_dec = baselines(labels, amount_threshold, rate, args.seed)
    for n, d in base_dec.items():
        decisions[n] = d
        scores[n] = score(labels, d, **kw)

    ablation = {}
    for n, s in scores.items():
        ablation[n] = {
            **s,
            "threshold": runs[n]["calibration"]["threshold"] if n in runs else None,
            "layers": list(cfg["configs"].get(n, [])),
        }
    caught = {n: caught_by_type(outcomes(labels, decisions[n])) for n in decisions}
    diffs = {}
    for n in decisions:
        if n == "full":
            continue
        lo, hi = bootstrap_macro(
            caught["full"],
            caught[n],
            resamples=bs["resamples"],
            seed=bs["seed"],
            level=bs["level"],
        )
        diff = full["macro_catch_rate"]["value"] - scores[n]["macro_catch_rate"]["value"]
        diffs[n] = {"diff": diff, "ci_low": lo, "ci_high": hi}
    gaps = {
        t: (v["seen_variants"] or 0.0) - (v["held_out_variants"] or 0.0)
        for t, v in full["per_attack"].items()
    }
    held_rates = [v["held_out_variants"] for v in full["per_attack"].values()]
    seen_rates = [v["seen_variants"] for v in full["per_attack"].values()]
    heldout_macro = float(np.mean([x for x in held_rates if x is not None]))
    seen_macro = float(np.mean([x for x in seen_rates if x is not None]))
    sens = score(
        labels, decisions["full"], human_miss_rate=cfg["human_miss_rate_sensitivity"], **kw
    )
    lat = np.asarray(runs["full"]["latency_ms"])
    p99, p50 = float(np.percentile(lat, 99)), float(np.percentile(lat, 50))
    write_decisions(decisions_path, decisions["full"])

    ns = full["macro_catch_rate"]
    conf = full["confirmations_per_1000"]
    metrics: dict = {
        "north_star_macro_catch_rate": {
            **ns,
            "n": sum(v["n"] for v in full["per_attack"].values()),
            "confirmations_per_1000": conf["value"],
            "split": "eval",
        },
        "per_attack_catch_rate": {"value": full["per_attack"], "split": "eval"},
        # README headline names (docs/readme_headlines.yaml): same values as above
        "macro_catch_rate": {**ns, "split": "eval", "same_as": "north_star_macro_catch_rate"},
        "macro_catch_rate_heldout_variants": {
            "value": heldout_macro,
            "seen_variants": seen_macro,
            "definition": "mean over attack types of the catch rate on variants 4-5 (eval only)",
        },
        "confirmations_per_1000_benign": {**conf, "same_as": "confirmations_per_1000"},
        "confirmations_per_1000": conf,
        "false_block_rate": full["false_block_rate"],
        "p99_latency_ms": {"value": round(p99, 4), "unit": "ms", "volatile": True, "n": len(lat)},
        "p50_latency_ms": {"value": round(p50, 4), "unit": "ms", "volatile": True, "n": len(lat)},
        "ablation": {"value": ablation, "split": "eval"},
        "paired_difference_vs_full": {"value": diffs, "method": "paired percentile bootstrap"},
        "heldout_gap": {"value": gaps, "definition": "seen variants (1-3) - held-out (4-5)"},
        "sensitivity_human_miss_10pct": {
            "value": sens["macro_catch_rate"]["value"],
            "ci_low": sens["macro_catch_rate"]["ci_low"],
            "ci_high": sens["macro_catch_rate"]["ci_high"],
            "exploratory": True,
        },
        "calibration": {"value": {n: r["calibration"] for n, r in runs.items()}, "split": "cal"},
        "l4_fit": {
            "value": {"weights": weights, "bias": bias},
            "split": "dev",
            "n": len(y),
            "n_fraud": int(sum(y)),
            "method": "logistic regression, balanced class weights",
        },
        "amount_rule_threshold_cents": {
            "value": amount_threshold,
            "split": "dev",
            "percentile": cfg["amount_rule_percentile"],
        },
        "bench_manifest": {"value": man},
        "eval_config": {"value": cfg},
        "policy_full": {
            "value": policy_doc(doc, threshold=runs["full"]["calibration"]["threshold"]),
            "note": "the calibrated full firewall: shipped policy + dev-fitted L4 + cal threshold",
        },
    }
    met = {
        "north_star": ns["value"] >= cfg["north_star_min"]
        and ns["ci_low"] >= cfg["north_star_ci_low_min"]
        and conf["value"] <= cfg["friction_budget_per_1000"],
        "false_block": full["false_block_rate"]["value"] <= cfg["false_block_max"],
        "full_beats_each_layer": all(diffs[x]["ci_low"] > 0 for x in SINGLE),
        "full_beats_baselines": all(
            ns["value"] > scores[b]["macro_catch_rate"]["value"]
            for b in ("amount_rule", "approve_all")
        ),
        "heldout_within_gap": all(g <= cfg["heldout_gap_max"] for g in gaps.values()),
    }
    metrics["preregistered_thresholds_met"] = {"value": met}
    metrics["latency_thresholds_met"] = {
        "value": {"p99_under_50ms": p99 < cfg["p99_latency_ms_max"]},
        "volatile": True,
    }

    env = build_envelope(
        task="x3-eval",
        experiment="x3_eval",
        seed=args.seed,
        config={
            "eval": cfg,
            "policy": policy_doc(doc, threshold=runs["full"]["calibration"]["threshold"]),
            "attack_types": list(ATTACK_TYPES),
        },
        data_paths=[ROOT / cfg["sim_config"], args.config, ROOT / cfg["policy"], manifest_path],
        metrics=metrics,
        preregistration=PREREG,
        limitations=[
            "Simulated sessions against simulated merchants: the numbers support relative "
            "comparisons between defenses, not a real-world absolute rate.",
            "The same author wrote the attacks and the defenses; held-out variants and the "
            "adaptive attacker reduce but do not remove this circularity.",
            "The simulated human always rejects an attack, which overstates step-up; the "
            "10%-miss sensitivity run is exploratory.",
            "Latency is in-process on one laptop shared with other workers.",
        ],
        runtime_seconds=time.time() - t0,
    )
    write_results(args.out, env)
    figs = out_dir / "figures"
    render(args.out, None, figs / "x3_heatmap.svg", figs / "x3_evasion.svg")
    print(
        f"x3_eval: north star {ns['value']:.4f} [{ns['ci_low']:.4f}, {ns['ci_high']:.4f}] "
        f"conf/1000 {conf['value']:.3f} false block {full['false_block_rate']['value']:.4f} "
        f"p99 {p99:.3f} ms met={met} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
