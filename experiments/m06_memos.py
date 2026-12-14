"""M6 memos, step 2: measure the rule verifier on the frozen memo sets.

    python experiments/m06_memos.py --seed 42

Reads results/lab/m6_memos/ (frozen by experiments/m06_memo_sets.py) and writes
results/lab/m6_memos.json.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.explain.experiment import load_config, run_memos  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m6_memos.json"))
    args = ap.parse_args(argv)
    env = run_memos(load_config(args.config), seed=args.seed, out_json=args.out, log=print)
    for name, c in env["metrics"]["preregistered_criteria"]["value"].items():
        print(f"criterion {name}: pass={c['pass']}")
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
