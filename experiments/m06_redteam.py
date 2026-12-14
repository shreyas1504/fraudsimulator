"""M6: constrained black-box red-team vs the M3 winner, with adversarial retraining.

    python experiments/m06_redteam.py --seed 42

Writes results/lab/m6_redteam.json and the figure drawn from it only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.redteam.experiment import load_config, run_redteam  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m6_redteam.json"))
    ap.add_argument(
        "--figure", default=str(ROOT / "results" / "lab" / "figures" / "m6_redteam.png")
    )
    ap.add_argument("--no-figure", action="store_true")
    args = ap.parse_args(argv)
    try:
        env = run_redteam(
            load_config(args.config),
            seed=args.seed,
            out_json=args.out,
            out_figure=None if args.no_figure else args.figure,
            log=print,
        )
    except FileNotFoundError as e:
        print(f"m6-redteam: {e}", file=sys.stderr)
        return 2
    for name, c in env["metrics"]["preregistered_criteria"]["value"].items():
        print(f"criterion {name}: pass={c['pass']}")
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
