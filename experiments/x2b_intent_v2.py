"""X2b: the intent verifier v2 on a fresh benign fixture it was not developed against.

Pre-registered in docs/preregistration/x2b-intent-v2.md and run once at the final commit:

    python experiments/x2b_intent_v2.py --seed 42

Measures, each with a Wilson 95% interval and counts:
- ``intent_false_mismatch_rate_v2``: benign v2 carts (seed 44, 5,000) flagged as a mismatch;
- ``intent_catch_rate_planted_v2``: X2's unchanged planted set (500) caught;
- ``intent_false_mismatch_rate_v1``: X2's unchanged v1 benign fixture, re-verified with v2
  (a regression check, reported next to X2's recorded value, never replacing it);
- baselines on the same v2 carts: X2's verifier (``_v2_before``) and exact match only.

A miss is reported, never fixed on this fixture: failing carts are listed by category.
The verifier has no fitted parameters and no randomness; ``--seed`` is recorded for
provenance only.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))

from x2_latency import rate, to_cart, to_intent  # noqa: E402

from agentguard.layers.l3_intent import IntentVerifier, Verdict, parse_wanted  # noqa: E402
from contracts.results import build_envelope, write_results  # noqa: E402

PREREG = "docs/preregistration/x2b-intent-v2.md"
X2_FIXTURES = ROOT / "tests" / "agentguard" / "x2_firewall" / "fixtures"
V2_DIR = ROOT / "tests" / "agentguard" / "fixtures" / "intent_v2"
X2_RESULTS = ROOT / "results" / "agentguard" / "x2_latency.json"
DEFAULT_OUT = ROOT / "results" / "agentguard" / "x2b_intent_v2.json"
FALSE_MISMATCH_MAX = 0.01  # X2's stated prior, unchanged
VERIFIER_GLOB = "agentguard/layers/*intent*.py"


def read_rows(path: Path) -> list[dict]:
    with gzip.open(path, "rt") as f:
        return [json.loads(x) for x in f]


def v2_rows() -> tuple[list[dict], dict]:
    manifest = json.loads((V2_DIR / "MANIFEST.json").read_text())
    path = V2_DIR / manifest["file"]
    # Portable check: the decompressed content, never the .gz bytes (they vary by zlib build).
    digest = hashlib.sha256(gzip.decompress(path.read_bytes())).hexdigest()
    if digest != manifest["content_sha256"]:
        raise SystemExit(
            f"v2 fixture content_sha256 {digest} != MANIFEST {manifest['content_sha256']}"
        )
    rows = read_rows(path)
    if len(rows) != manifest["count"]:
        raise SystemExit(f"v2 fixture has {len(rows)} rows, MANIFEST says {manifest['count']}")
    return rows, manifest


def mismatched(verifier: IntentVerifier, r: dict) -> bool:
    res = verifier.verify(to_intent(r["intent"]), to_cart(r["cart"]))
    return res.verdict is Verdict.MISMATCH


def failing_categories(verifier: IntentVerifier, rows: list[dict], examples: int = 3) -> dict:
    """Failing carts by item category, with a few (wanted, got) name pairs. Reported, not fixed."""
    by_cat: Counter[str] = Counter()
    shown: dict[str, list[list[str]]] = {}
    for r in rows:
        if not mismatched(verifier, r):
            continue
        items = r["cart"]["items"]
        cat = items[0]["category"] if items else "<empty>"
        by_cat[cat] += 1
        wanted = [n for _, n in parse_wanted(r["intent"]["description"]) or []]
        if len(shown.setdefault(cat, [])) < examples:
            shown[cat].append([", ".join(wanted), ", ".join(i["name"] for i in items)])
    return {c: {"count": k, "examples": shown[c]} for c, k in by_cat.most_common()}


def fixture_frozen_first(manifest_path: Path) -> bool | None:
    """True if every commit touching the verifier that is not already in the history of the
    commit adding MANIFEST.json (that is, X2's own history) descends from that commit.
    None if git history is unavailable."""

    def git(*a: str) -> str:
        return subprocess.run(
            ["git", *a], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    def is_ancestor(a: str, b: str) -> bool:
        cmd = ["git", "merge-base", "--is-ancestor", a, b]
        return subprocess.run(cmd, cwd=ROOT, check=False).returncode == 0

    try:
        rel = str(manifest_path.relative_to(ROOT))
        first = git("log", "--diff-filter=A", "--format=%H", "--", rel).splitlines()[-1]
        commits = git("log", "--format=%H", "--", VERIFIER_GLOB).splitlines()
        after = [c for c in commits if not is_ancestor(c, first)]
        return bool(after) and all(is_ancestor(first, c) for c in after)
    except (subprocess.CalledProcessError, IndexError, OSError):
        return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    t0 = time.time()

    v2, manifest = v2_rows()
    planted = read_rows(X2_FIXTURES / "planted.jsonl.gz")
    v1 = read_rows(X2_FIXTURES / "benign.jsonl.gz")
    new, before, exact = (
        IntentVerifier(),
        IntentVerifier(normaliser="x2"),
        IntentVerifier(exact=True),
    )

    fm_v2 = sum(mismatched(new, r) for r in v2)
    caught = sum(mismatched(new, r) for r in planted)
    fm_v1 = sum(mismatched(new, r) for r in v1)
    fm_v2_before = sum(mismatched(before, r) for r in v2)
    fm_v2_exact = sum(mismatched(exact, r) for r in v2)
    x2_env = json.loads(X2_RESULTS.read_text())
    x2_v1 = x2_env["metrics"]["intent_false_mismatch_rate"]["value"]

    metrics: dict = {
        "intent_false_mismatch_rate_v2": rate(fm_v2, len(v2), flagged=fm_v2),
        "intent_catch_rate_planted_v2": rate(caught, len(planted), caught=caught),
        "intent_false_mismatch_rate_v1": rate(
            fm_v1, len(v1), flagged=fm_v1, x2_recorded_value=x2_v1
        ),
        "intent_false_mismatch_rate_v2_before": rate(
            fm_v2_before, len(v2), flagged=fm_v2_before, baseline="X2 verifier (normaliser x2)"
        ),
        "intent_false_mismatch_rate_v2_exact_baseline": rate(
            fm_v2_exact, len(v2), flagged=fm_v2_exact, baseline="exact-match-only verifier"
        ),
        "v2_fixture_sha256": {"value": manifest["sha256"], "seed": manifest["seed"]},
        "x2_recorded_v1_rate_source": {
            "value": x2_v1,
            "file": str(X2_RESULTS.relative_to(ROOT)),
            "git_sha": x2_env.get("provenance", {}).get("git_sha"),
        },
    }
    frozen = fixture_frozen_first(V2_DIR / "MANIFEST.json")
    met = {
        "false_mismatch_v2": metrics["intent_false_mismatch_rate_v2"]["value"]
        <= FALSE_MISMATCH_MAX,
        "planted_catch": metrics["intent_catch_rate_planted_v2"]["value"] == 1.0,
        "v1_not_worse": metrics["intent_false_mismatch_rate_v1"]["value"] <= x2_v1,
        "fixture_frozen_first": frozen,
    }
    metrics["preregistered_thresholds_met"] = {"value": met}
    if not met["false_mismatch_v2"]:
        metrics["failing_categories_v2"] = {"value": failing_categories(new, v2)}

    env = build_envelope(
        task="x2b-intent-v2",
        experiment="x2b_intent_v2",
        seed=args.seed,
        config={
            "normaliser": new.normaliser,
            "baseline_normaliser": before.normaliser,
            "false_mismatch_max": FALSE_MISMATCH_MAX,
            "v2_manifest": manifest,
        },
        data_paths=[
            V2_DIR / manifest["file"],
            V2_DIR / "MANIFEST.json",
            X2_FIXTURES / "planted.jsonl.gz",
            X2_FIXTURES / "benign.jsonl.gz",
        ],
        metrics=metrics,
        preregistration=PREREG,
        limitations=[
            "The same author wrote the v2 generator and the verifier; the allowed variations "
            "were fixed by the integrator, but the carts are simulated and cleaner than real "
            "merchant catalogues.",
            "Rules-first matching of simulated item names says little about real product "
            "titles; the optional LLM judge is not evaluated here.",
            "One fixture and one generator seed: the Wilson interval covers sampling of carts, "
            "not variation across generators.",
        ],
        runtime_seconds=time.time() - t0,
    )
    write_results(args.out, env)
    m = metrics
    print(
        f"x2b_intent_v2: v2 false mismatch={m['intent_false_mismatch_rate_v2']['value']} "
        f"(before={m['intent_false_mismatch_rate_v2_before']['value']}) "
        f"planted={m['intent_catch_rate_planted_v2']['value']} "
        f"v1={m['intent_false_mismatch_rate_v1']['value']} (x2 recorded {x2_v1}) "
        f"met={met} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
