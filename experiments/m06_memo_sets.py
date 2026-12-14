"""M6 memos, step 1: generate and freeze the planted, grounded and embellished memo sets.

    python experiments/m06_memo_sets.py --seed 42

Run once and commit results/lab/m6_memos/ before the verifier exists (pre-registration).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.explain.memo_sets import generate_sets, load_config  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    args = ap.parse_args(argv)
    man = generate_sets(load_config(args.config), seed=args.seed)
    print(f"alerts {man['alerts']} ({man['model']}); files: {man['files']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
