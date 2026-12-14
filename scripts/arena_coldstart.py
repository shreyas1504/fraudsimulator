#!/usr/bin/env python3
"""Measure the Agent Checkout Arena's cold start: fresh interpreter, imports, first decision.

    python scripts/arena_coldstart.py [--out results/arena_coldstart.json] [--runs 3]

Each run is a new Python process that imports the arena logic (``app/shell/arena.py``, which
imports the real firewall and simulator) and makes its first real ``Firewall.check`` decision.
The median is recorded as a volatile timing metric (a wall-clock measurement is not part of the
determinism hash) with the budget from the X4 task card. It measures the Python side only: the
Streamlit server start and a sleeping free host's wake-up are outside it, and the page says so.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts.results import build_envelope, results_hash, write_results  # noqa: E402

BUDGET_SECONDS = 15.0
CHILD = """
import json, sys, time
t0 = time.perf_counter()
sys.path.insert(0, {app!r})
from shell.arena import load_policy, run_scenario
doc, _ = load_policy()
s = run_scenario("prompt_injection", variant=1, seed=1, policy=doc)
print(json.dumps({{"seconds": time.perf_counter() - t0, "action": s.pays[0].decision.action.value}}))
"""


def one_run() -> dict:
    out = subprocess.run(
        [sys.executable, "-c", CHILD.format(app=str(ROOT / "app"))],
        capture_output=True,
        text=True,
        check=True,
        cwd=ROOT,
        timeout=120,
    )
    return json.loads(out.stdout.strip().splitlines()[-1])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results" / "arena_coldstart.json"))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument(
        "--keep-if-same",
        action="store_true",
        help="do not rewrite the file when its results hash is unchanged (timings differ run to run)",
    )
    args = ap.parse_args(argv)

    t0 = time.time()
    runs = [one_run() for _ in range(args.runs)]
    seconds = [r["seconds"] for r in runs]
    env = build_envelope(
        task="x4-arena",
        experiment="arena_coldstart",
        seed=1,
        config={
            "runs": args.runs,
            "scenario": "prompt_injection/1/seed 1",
            "budget": BUDGET_SECONDS,
        },
        data_paths=[],
        metrics={
            "cold_start_seconds": {
                "value": statistics.median(seconds),
                "unit": "seconds",
                "n": args.runs,
                "budget": BUDGET_SECONDS,
                "volatile": True,
                "note": "median over fresh processes: import of the arena logic, the real "
                "firewall and simulator, then the first decision; excludes the web server start",
            },
            "first_decision_action": {"value": runs[0]["action"]},
        },
        preregistration=None,
        limitations=[
            "Wall-clock on one machine; free hosts are slower and a sleeping host adds its own "
            "wake-up time, which this does not measure.",
            "Simulated shopper and attack; no real payment or merchant is involved.",
        ],
        runtime_seconds=time.time() - t0,
    )
    out = Path(args.out)
    if (
        args.keep_if_same
        and out.exists()
        and results_hash(json.loads(out.read_text())) == results_hash(env)
    ):
        print("arena cold start: results hash unchanged, file kept")
    else:
        write_results(out, env)
    print(f"arena cold start: median {statistics.median(seconds):.2f}s over {args.runs} runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
