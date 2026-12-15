"""M4: class-conditional split conformal false-alert control and the drift failure demo.

    python experiments/m04_conformal.py --seed 42

Writes results/lab/m4_conformal.json and the figure drawn from it only.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.models.conformal_experiment import load_config, run_conformal  # noqa: E402


def figure_for(out: str | Path) -> Path:
    """The figure drawn from a results file: results/lab/figures/<its name>.png, so the real-data
    run never overwrites the simulator figure."""
    return ROOT / "results" / "lab" / "figures" / f"{Path(out).stem}.png"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    ap.add_argument("--out", default=str(ROOT / "results" / "lab" / "m4_conformal.json"))
    ap.add_argument("--figure", default=None, help="default: figures/<results file name>.png")
    ap.add_argument("--no-figure", action="store_true")
    args = ap.parse_args(argv)
    try:
        env = run_conformal(
            load_config(args.config),
            seed=args.seed,
            out_json=args.out,
            out_figure=None if args.no_figure else (args.figure or figure_for(args.out)),
            log=print,
        )
    except FileNotFoundError as e:
        print(f"m4-conformal: {e}", file=sys.stderr)
        return 2
    for name, crit in env["metrics"]["preregistered_criteria"]["value"].items():
        print(f"{name}: mean within 2 se {crit['mean_within_2se']}")
        print(f"{name}: share within binomial bound {crit['share_within_binomial']}")
        d = crit["drift_breaks"]
        print(
            f"{name}: drift alpha={d['alpha']} delta={d['delta']} rate {d['false_alert_rate']:.4f}"
            f" ({d['ratio_to_alpha']:.2f}x alpha) pass={d['pass']}"
        )
    print(f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
