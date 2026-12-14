"""M4: calibrated three-way decision policy vs the best single threshold.

    python experiments/m04_decision.py --seed 42

Writes results/lab/m4_decision.json and the figure drawn from it only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.decision.m4 import load_config, run_m4  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m4_decision.json"))
    ap.add_argument(
        "--figure", default=str(ROOT / "results" / "lab" / "figures" / "m4_decision.png")
    )
    ap.add_argument("--no-figure", action="store_true")
    args = ap.parse_args(argv)
    try:
        env = run_m4(
            load_config(args.config),
            seed=args.seed,
            out_json=args.out,
            out_figure=None if args.no_figure else args.figure,
            log=print,
        )
    except FileNotFoundError as e:
        print(f"m4: {e}", file=sys.stderr)
        return 2
    for name, res in env["metrics"]["datasets"]["value"].items():
        if res["status"] != "ok":
            continue
        s = res["saving"]
        print(
            f"{name}: calibrator {res['chosen_calibrator']}, three-way {res['policies']['three_way']['chosen_mode']}, "
            f"saving per 10k {s['value']:.2f} [{s['ci_low']:.2f}, {s['ci_high']:.2f}]"
        )
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
