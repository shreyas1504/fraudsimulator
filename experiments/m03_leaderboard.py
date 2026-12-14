"""M3: cross-dataset leaderboard of five detectors (simulator always; ULB, PaySim when present).

    python experiments/m03_leaderboard.py --seed 42

Writes results/lab/m3_leaderboard.json and the rank figure drawn from it only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.eval.leaderboard import load_config, run_m3  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m3_leaderboard.json"))
    ap.add_argument(
        "--figure", default=str(ROOT / "results" / "lab" / "figures" / "m3_leaderboard.png")
    )
    ap.add_argument("--no-figure", action="store_true")
    args = ap.parse_args(argv)
    env = run_m3(
        load_config(args.config),
        seed=args.seed,
        out_json=args.out,
        out_figure=None if args.no_figure else args.figure,
        log=print,
    )
    table = env["metrics"]["leaderboard"]["value"]
    for name, res in table.items():
        if res["status"] != "ok":
            continue
        order = ", ".join(
            f"{r['rank']}. {r['model']} {r['pr_auc']['value']:.4f}" for r in res["ranking"]
        )
        print(f"{name}: {order}; mean tau {res['rank_stability']['mean_tau']:.3f}")
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
