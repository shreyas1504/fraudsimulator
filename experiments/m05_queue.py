"""M5 queue: FIFO vs probability vs expected-loss review ordering, and staffing.

    python experiments/m05_queue.py --seed 42

Writes results/lab/m5_queue.json and the figure drawn from it only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.queue.experiment import load_config, run_queue  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m5_queue.json"))
    ap.add_argument("--figure", default=str(ROOT / "results" / "lab" / "figures" / "m5_queue.png"))
    ap.add_argument("--no-figure", action="store_true")
    args = ap.parse_args(argv)
    env = run_queue(
        load_config(args.config),
        seed=args.seed,
        out_json=args.out,
        out_figure=None if args.no_figure else args.figure,
        log=print,
    )
    m = env["metrics"]
    for r in m["validity"]["value"]["settings"]:
        print(
            f"validity (A1) rho={r['rho']}: mean signed rel error "
            f"{r['mean_signed_rel_error']:+.4f} (se {r['standard_error']:.4f}) pass={r['pass']}"
        )
    table = m["utilisation"]["value"]
    if "status" in table:
        print("policy results withheld (validity check failed)")
        table = m["unreported_results_for_review"]["value"]["utilisation"]
    for rho, row in table.items():
        g = row["gains"]["expected_loss_vs_fifo"]
        print(
            f"rho={rho}: expected_loss vs fifo {g['value']:+.3f} [{g['ci_low']:+.3f}, {g['ci_high']:+.3f}]"
        )
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
