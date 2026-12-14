"""M5: naive vs IPW fraud-rate and recall estimates under a review feedback loop.

    python experiments/m05_selection_bias.py --seed 42

Writes results/lab/m5_selection_bias.json.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.bias.m5 import load_config, run_m5  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m5_selection_bias.json"))
    args = ap.parse_args(argv)
    env = run_m5(load_config(args.config), seed=args.seed, out_json=args.out, log=print)
    d = env["metrics"]["settings"]["value"]["default"]["summary"]
    for target in ("fraud_rate", "recall"):
        parts = []
        for est, s in d[target].items():
            parts.append(
                f"{est} bias {s['rel_bias']['value']:+.3f} cov {s['coverage']['value']:.2f}"
            )
        print(f"{target}: " + "; ".join(parts))
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
