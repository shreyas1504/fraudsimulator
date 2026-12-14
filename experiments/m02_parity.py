"""M2: offline (DuckDB) vs online (Redis) feature parity on the replayed simulator stream.

python experiments/m02_parity.py --seed 42   ->  results/lab/m2_parity.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fraudlab.features.parity import load_config, run_parity  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--config", default=None)
    args = ap.parse_args(argv)
    out = ROOT / "results" / "lab" / "m2_parity.json"
    env = run_parity(load_config(args.config), args.seed, out)
    m = env["metrics"]
    print(
        f"m2 parity: {m['events']['value']} events, {m['compared']['value']} compared, "
        f"{m['too_late_dropped']['value']} too late, {m['mismatches']['value']} mismatches -> "
        f"{out.relative_to(ROOT)}"
    )
    return 0 if m["mismatches"]["value"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
