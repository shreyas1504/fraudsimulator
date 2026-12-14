"""M1: why my first fraud model lied. Leaky vs honest PR-AUC, ablation, bootstrap CIs.

    python experiments/m01_leaky_vs_honest.py --seed 42             # stand-in (CI, simulated)
    python experiments/m01_leaky_vs_honest.py --seed 42 --data ulb  # real ULB, when present

Writes results/lab/m1_leaky_vs_honest[_ulb].json and the waterfall figure drawn from it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.eval.m1 import load_config, run_m1  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--data", choices=["standin", "ulb"], default="standin")
    args = ap.parse_args(argv)
    suffix = "" if args.data == "standin" else "_ulb"
    out = ROOT / "results" / "lab" / f"m1_leaky_vs_honest{suffix}.json"
    fig = ROOT / "results" / "lab" / "figures" / f"m1_waterfall{suffix}.png"
    try:
        env = run_m1(load_config(args.config), args.seed, args.data, out, fig)
    except FileNotFoundError as e:
        print(f"m1: {e}", file=sys.stderr)
        return 2
    m = env["metrics"]
    print(
        f"m1 [{env['data_kind']}] leaky={m['leaky_pr_auc']['value']:.4f} "
        f"honest={m['honest_pr_auc']['value']:.4f} inflation={m['inflation_pr_auc']['value']:.4f} "
        f"CI=[{m['inflation_pr_auc']['ci_low']:.4f}, {m['inflation_pr_auc']['ci_high']:.4f}] -> {out.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
