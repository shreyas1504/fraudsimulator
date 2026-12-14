"""X2: firewall exactness and latency (docs/preregistration/x2-firewall.md).

    python experiments/x2_latency.py --seed 42 [--quick] [--out PATH]

Measures, exactly as pre-registered:
- L1 exactness: 10,000 single-field mutations (Hypothesis, seed 42) must all be declined by L1;
  10,000 untouched valid mandates must all be accepted.
- Log tamper detection: 1,000 random tamperings (edit, delete, swap, truncate the middle) of
  50-entry chains.
- Intent verifier on the frozen fixtures: catch rate on 500 planted mismatches, false-mismatch
  rate on 5,000 benign carts, and the exact-match baseline.
- Latency of ``Firewall.check`` on 10,000 decisions (5,000 benign, 5,000 attack, shuffled with
  the seed) after a 1,000-decision warm-up; baselines: approve-all and signature-only.
- Reason-trace coverage over those decisions.
Wall-clock metrics carry ``"volatile": true`` (see .agents/requests.md REQ-2); every other
metric, including a hash of all decisions, is deterministic for a given seed.
"""

from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from hypothesis import HealthCheck, Phase, given, settings  # noqa: E402
from hypothesis import seed as hseed  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from agentguard import Firewall, context_from_event  # noqa: E402
from agentguard.decision_log import DecisionLog, verify_chain  # noqa: E402
from agentguard.layers.l2_policy import load_policy  # noqa: E402
from agentguard.layers.l3_intent import IntentVerifier, Verdict  # noqa: E402
from agentguard.sim import Simulator, load_config  # noqa: E402
from agentguard.sim.config import DEFAULT_CONFIG_PATH  # noqa: E402
from contracts.canonical import canonical_json, sha256_hex  # noqa: E402
from contracts.mandate import Cart, CartItem, Intent  # noqa: E402
from contracts.policy import Action, ReasonTrace  # noqa: E402
from contracts.results import build_envelope, write_results  # noqa: E402
from contracts.validate import validate  # noqa: E402

PREREG = "docs/preregistration/x2-firewall.md"
POLICY_PATH = ROOT / "configs" / "agentguard" / "policy.yaml"


def x2_policy() -> dict:
    """The shipped policy with L3 pinned to the X2 normaliser, so X2's recorded numbers stay
    reproducible after X2b changed the default (see docs/preregistration/x2b-intent-v2.md)."""
    doc = load_policy(POLICY_PATH)
    doc["l3"]["normaliser"] = "x2"
    return doc


FIXTURES = ROOT / "tests" / "agentguard" / "x2_firewall" / "fixtures"
DEFAULT_OUT = ROOT / "results" / "agentguard" / "x2_latency.json"
LAYERS = {"L1", "L2", "L3", "L4"}

INTENT_FIELDS = [
    ("mandate_id",),
    ("user_id",),
    ("agent_id",),
    ("issued_at",),
    ("expires_at",),
    ("nonce",),
    ("intent", "description"),
    ("intent", "max_amount_cents"),
    ("intent", "currency"),
    ("intent", "categories"),
    ("intent", "merchant_allowlist"),
    ("intent", "cumulative_cap_cents"),
    ("signature", "value"),
    ("signature", "key_id"),
]
CART_FIELDS = [
    ("mandate_id",),
    ("user_id",),
    ("agent_id",),
    ("issued_at",),
    ("expires_at",),
    ("nonce",),
    ("cart", "intent_mandate_hash"),
    ("cart", "merchant_id"),
    ("cart", "total_cents"),
    ("cart", "currency"),
    ("cart", "items"),
    ("signature", "value"),
    ("signature", "key_id"),
]


# --- helpers ---------------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def rate(k: int, n: int, **extra) -> dict:
    lo, hi = wilson(k, n)
    return {"value": k / n if n else None, "ci_low": lo, "ci_high": hi, "n": n, **extra}


def timing(ms: float, **extra) -> dict:
    return {"value": round(ms, 4), "unit": "ms", "volatile": True, **extra}


def mutate(value, k: int):
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + 1 + k % 1000
    if isinstance(value, str):
        if len(value) == 64 and all(c in "0123456789abcdef" for c in value):
            return ("0" if value[0] != "0" else "1") + value[1:]
        return value[:-1] + ("A" if not value.endswith("A") else "B")
    if isinstance(value, list):
        if value and isinstance(value[0], dict):
            out = copy.deepcopy(value)
            out[0]["quantity"] += 1
            return out
        return [*value, "extra.example"]
    raise TypeError(type(value))


def get_path(d, path):
    for k in path:
        d = d[k]
    return d


def set_path(d, path, v):
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = v


def ctx_of(session, sub) -> dict:
    return context_from_event(sub.observed_event(), session.observations)


def rows(name: str) -> list[dict]:
    with gzip.open(FIXTURES / f"{name}.jsonl.gz", "rt") as f:
        return [json.loads(x) for x in f]


def to_intent(d):
    return Intent(
        d["description"],
        d["max_amount_cents"],
        d["currency"],
        tuple(d["categories"]),
        tuple(d["merchant_allowlist"]),
        d.get("cumulative_cap_cents"),
        d.get("max_payments"),
    )


def to_cart(d):
    return Cart(
        d.get("intent_mandate_hash", "0" * 64),
        d["merchant_id"],
        tuple(CartItem(**i) for i in d["items"]),
        d["total_cents"],
        d["currency"],
    )


def pct(xs: list[float], q: float) -> float:
    return float(np.percentile(np.asarray(xs), q, method="higher"))


# --- experiments -----------------------------------------------------------------------------
def l1_exactness(sim: Simulator, n: int, seed: int) -> dict:
    pool = sim.generate(max(200, n // 5), benign_only=True)
    fw = Firewall.from_policy(x2_policy(), keys=sim.key_registry, layers=("L1",))
    outcomes: list[tuple[str, tuple, bool]] = []

    @hseed(seed)
    @settings(
        max_examples=n,
        deadline=None,
        database=None,
        phases=[Phase.generate],
        suppress_health_check=list(HealthCheck),
    )
    @given(data=st.data())
    def run(data):
        s = data.draw(st.sampled_from(pool))
        sub = s.submissions[0]
        which = data.draw(st.sampled_from(["intent", "cart"]))
        path = data.draw(st.sampled_from(INTENT_FIELDS if which == "intent" else CART_FIELDS))
        intent, cart = s.intent.to_dict(), sub.cart.to_dict()
        target = intent if which == "intent" else cart
        try:
            old = get_path(target, path)
        except KeyError:
            path = ("nonce",)
            old = target["nonce"]
        set_path(target, path, mutate(old, data.draw(st.integers(0, 10_000))))
        d = fw.check(intent, cart, ctx_of(s, sub))
        rejected = d.action is Action.DECLINE and d.reasons[0].layer == "L1"
        outcomes.append((which, path, rejected))

    run()
    mutated_rejected = sum(r for _, _, r in outcomes)
    missed = sorted({f"{w}:{'.'.join(p)}" for w, p, r in outcomes if not r})

    valid = Simulator(sim.config, seed=seed + 1000)
    fw_valid = Firewall.from_policy(x2_policy(), keys=valid.key_registry, layers=("L1",))
    accepted = total = 0
    for s in valid.iter_sessions(n, benign_only=True):
        sub = s.submissions[0]
        total += 1
        accepted += fw_valid.check(s.intent, sub.cart, ctx_of(s, sub)).action is Action.APPROVE
        if total >= n:
            break
    return {
        "l1_reject_rate_mutated": rate(mutated_rejected, len(outcomes), missed=missed),
        "l1_accept_rate_valid": rate(accepted, total),
    }


def log_tamper(n: int, seed: int) -> dict:
    rng = random.Random(seed)
    detected = 0
    by_kind: dict[str, list[int]] = {}
    for t in range(n):
        log = DecisionLog()
        for k in range(50):
            log.append({"k": k, "action": ["approve", "step_up", "decline"][k % 3]})
        e = copy.deepcopy(log.entries)
        kind = ("edit", "delete", "swap", "truncate_middle")[t % 4]
        i = rng.randrange(50)
        if kind == "edit":
            e[i]["record"]["action"] = "approve" if e[i]["record"]["action"] != "approve" else "x"
        elif kind == "delete":
            del e[i]
        elif kind == "swap":
            j = rng.choice([x for x in range(50) if x != i])
            e[i], e[j] = e[j], e[i]
        else:
            lo = rng.randrange(1, 48)
            hi = rng.randrange(lo + 1, 49)
            del e[lo:hi]
        ok = not verify_chain(e, expected_head=log.head).ok
        detected += ok
        by_kind.setdefault(kind, [0, 0])
        by_kind[kind][0] += ok
        by_kind[kind][1] += 1
    return {
        "log_tamper_detection_rate": rate(detected, n, by_kind=by_kind),
        "plain_log_tamper_detection_rate": {
            "value": 0.0,
            "n": n,
            "baseline": "plain append-only file, no hashing (by construction)",
        },
    }


def intent_verifier() -> dict:
    planted, benign = rows("planted"), rows("benign")
    v, exact = IntentVerifier(normaliser="x2"), IntentVerifier(exact=True)

    def mism(verifier, r):
        return verifier.verify(to_intent(r["intent"]), to_cart(r["cart"])).verdict is (
            Verdict.MISMATCH
        )

    caught = [mism(v, r) for r in planted]
    by_kind: dict[str, list[int]] = {}
    for r, c in zip(planted, caught, strict=True):
        by_kind.setdefault(r["kind"], [0, 0])
        by_kind[r["kind"]][0] += c
        by_kind[r["kind"]][1] += 1
    fm = sum(mism(v, r) for r in benign)
    fm_exact = sum(mism(exact, r) for r in benign)
    return {
        "intent_catch_rate_planted": rate(sum(caught), len(planted), by_kind=by_kind),
        "intent_false_mismatch_rate": rate(fm, len(benign)),
        "intent_false_mismatch_rate_exact_baseline": rate(
            fm_exact, len(benign), baseline="exact-match-only verifier"
        ),
    }


def trace_ok(d) -> bool:
    try:
        validate(d.to_dict(), "decision_policy")
    except Exception:
        return False
    if not d.reasons or not ({r.layer for r in d.reasons} & LAYERS):
        return False
    if d.action is Action.APPROVE:
        return True
    first: ReasonTrace = d.reasons[0]
    return first.layer in LAYERS and not first.rule.endswith("_ok")


def latency(sim: Simulator, n: int, warmup: int, seed: int) -> dict:
    half = n // 2
    benign, attack = [], []
    for s in sim.iter_sessions(10**9):  # stop as soon as both pools are full
        for sub in s.submissions:
            if not s.is_attack:
                benign.append((s, sub))
            elif sub.event.ground_truth["is_fraud"]:
                attack.append((s, sub))
        if len(benign) >= half + warmup and len(attack) >= half:
            break
    rng = random.Random(seed)
    stream = benign[:half] + attack[:half]
    rng.shuffle(stream)
    warm = benign[half : half + warmup]
    payload = [(s.intent, sub.cart, ctx_of(s, sub)) for s, sub in stream]
    warm_payload = [(s.intent, sub.cart, ctx_of(s, sub)) for s, sub in warm]

    def measure(fw_factory, use_check=True):
        fw = fw_factory()
        if use_check:
            for i, c, x in warm_payload:
                fw.check(i, c, x)
        out, decisions = [], []
        for i, c, x in payload:
            t0 = time.perf_counter()
            d = fw.check(i, c, x) if use_check else None
            out.append((time.perf_counter() - t0) * 1000.0)
            decisions.append(d)
        return out, decisions

    full_ms, decisions = measure(lambda: Firewall.from_policy(x2_policy(), keys=sim.key_registry))
    sig_ms, _ = measure(
        lambda: Firewall.from_policy(x2_policy(), keys=sim.key_registry, layers=("L1",))
    )
    noop_ms, _ = measure(lambda: None, use_check=False)

    cov: dict[str, list[int]] = {}
    for d in decisions:
        cov.setdefault(d.action.value, [0, 0])
        cov[d.action.value][0] += trace_ok(d)
        cov[d.action.value][1] += 1
    covered = sum(v[0] for v in cov.values())
    dec_hash = sha256_hex(
        b"\n".join(
            canonical_json({k: v for k, v in d.to_dict().items() if k != "latency_ms"})
            for d in decisions
        )
    )
    return {
        "p50_latency_ms": timing(pct(full_ms, 50), n=len(full_ms)),
        "p99_latency_ms": timing(pct(full_ms, 99), n=len(full_ms)),
        "max_latency_ms": timing(max(full_ms), n=len(full_ms)),
        "p99_latency_ms_signature_only": timing(pct(sig_ms, 99), baseline="L1 only"),
        "p99_latency_ms_noop": timing(pct(noop_ms, 99), baseline="approve-all no-op"),
        "reason_trace_coverage": rate(covered, len(decisions), by_action=cov),
        "decision_counts": {
            "value": {a: v[1] for a, v in sorted(cov.items())},
            "n": len(decisions),
        },
        "decisions_hash": {"value": dec_hash, "n": len(decisions)},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--quick", action="store_true", help="small N (smoke test only)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    t0 = time.time()

    n_l1, n_log, n_lat, warm = (10_000, 1_000, 10_000, 1_000)
    if args.quick:
        n_l1, n_log, n_lat, warm = (200, 80, 400, 100)
    sim_cfg = load_config()
    metrics: dict = {}
    metrics.update(l1_exactness(Simulator(sim_cfg, seed=args.seed), n_l1, args.seed))
    metrics.update(log_tamper(n_log, args.seed))
    metrics.update(intent_verifier())
    metrics.update(latency(Simulator(sim_cfg, seed=args.seed + 1), n_lat, warm, args.seed))

    thresholds = {
        "l1_exact": metrics["l1_reject_rate_mutated"]["value"] == 1.0
        and metrics["l1_accept_rate_valid"]["value"] == 1.0,
        "log_exact": metrics["log_tamper_detection_rate"]["value"] == 1.0,
        "intent_catch": metrics["intent_catch_rate_planted"]["value"] == 1.0,
        "intent_false_mismatch": metrics["intent_false_mismatch_rate"]["value"] <= 0.01,
        "reason_trace": metrics["reason_trace_coverage"]["value"] == 1.0,
    }
    metrics["preregistered_thresholds_met"] = {"value": thresholds}
    metrics["latency_thresholds_met"] = {
        "value": {
            "p99_under_50ms": metrics["p99_latency_ms"]["value"] < 50.0,
            "p50_under_5ms": metrics["p50_latency_ms"]["value"] < 5.0,
        },
        "volatile": True,
    }

    config = {
        "policy": x2_policy(),
        "sim_config_hash": sim_cfg.hash(),
        "n": {"l1": n_l1, "log": n_log, "latency": n_lat, "warmup": warm},
        "quick": args.quick,
    }
    limitations = [
        "The planted mismatches are authored by the same project; they do not show that the "
        "verifier handles mismatches an outside attacker would invent.",
        "Latency is in-process and single-threaded on one laptop shared with other workers; it "
        "excludes network, the optional LLM call and the Redis store.",
        "Cryptographic correctness is tested against our own use of the cryptography library's "
        "Ed25519, not audited.",
        "Simulated carts only; real merchant catalogues are messier.",
        "The benign-cart fixture's name variations include generator artifacts (a plural "
        "applied after a pack-size suffix or a trailing number); the fixture is frozen, so "
        "they count as false mismatches here.",
    ]
    env = build_envelope(
        task="x2-firewall",
        experiment="x2_latency",
        seed=args.seed,
        config=config,
        data_paths=[
            FIXTURES / "planted.jsonl.gz",
            FIXTURES / "benign.jsonl.gz",
            DEFAULT_CONFIG_PATH,
            POLICY_PATH,
        ],
        metrics=metrics,
        preregistration=PREREG,
        limitations=limitations,
        runtime_seconds=time.time() - t0,
    )
    write_results(args.out, env)
    m = metrics
    print(
        f"x2_latency: p50={m['p50_latency_ms']['value']}ms p99={m['p99_latency_ms']['value']}ms "
        f"l1_reject={m['l1_reject_rate_mutated']['value']} "
        f"l1_accept={m['l1_accept_rate_valid']['value']} "
        f"log={m['log_tamper_detection_rate']['value']} "
        f"intent_catch={m['intent_catch_rate_planted']['value']} "
        f"false_mismatch={m['intent_false_mismatch_rate']['value']} "
        f"trace={m['reason_trace_coverage']['value']} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
