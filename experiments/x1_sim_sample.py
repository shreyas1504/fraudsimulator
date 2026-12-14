"""X1: write a small, seeded sample of simulated agent sessions (JSON Lines) for the app.

    python experiments/x1_sim_sample.py [--n 100] [--seed 42] [--out PATH]

Each line is one session with its signed intent and cart mandates, payment_attempt events,
page observations and ground truth. Same seed and config -> byte-identical file.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.sim import Simulator, load_config, stream_hash  # noqa: E402
from contracts.canonical import canonical_json  # noqa: E402

DEFAULT_OUT = ROOT / "results" / "agentguard" / "x1_sim_sample.jsonl"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=None, help="default: seed in sim.yaml")
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)

    sim = Simulator(load_config(args.config), seed=args.seed)
    sessions = sim.generate(args.n)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("wb") as f:
        for s in sessions:
            f.write(canonical_json(s.to_dict()) + b"\n")
    n_attacks = sum(s.is_attack for s in sessions)
    print(
        f"x1_sim_sample: {len(sessions)} sessions ({n_attacks} attacks), seed {sim.seed}, "
        f"config {sim.config.hash()[:12]}, stream {stream_hash(sessions)[:12]} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
