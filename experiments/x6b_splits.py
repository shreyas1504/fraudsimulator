"""X6b: generate the fresh calibration (C3) and evaluation (E3) splits and write their manifest.

    python experiments/x6b_splits.py            # write the manifest
    python experiments/x6b_splits.py --check    # regenerate and compare with the committed one

Seeds, sizes and variants come from configs/agentguard/x6b.yaml, which restates
docs/preregistration/x6b-upgrades-e3.md. The manifest (seeds, counts and a sha256 stream hash per
split) is committed before any upgrade code changes (task acceptance 1). The splits themselves
are regenerated from their seeds whenever needed, so no split data is stored.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.bench.generate import (  # noqa: E402
    BenchSplit,
    SplitSpec,
    generate_split,
    manifest_entry,
)

CONFIG = ROOT / "configs" / "agentguard" / "x6b.yaml"
SPLITS = ("C3", "E3")


def load_config(path: Path = CONFIG) -> dict[str, Any]:
    return yaml.safe_load(path.read_text())


def fresh_split(cfg: dict[str, Any], name: str) -> BenchSplit:
    s = cfg["splits"][name]
    spec = SplitSpec(name, int(s["benign"]), int(s["attacks_per_type"]), tuple(s["variants"]))
    return generate_split(spec, cfg["master_seed"], seed=int(s["seed"]))


def manifest(cfg: dict[str, Any]) -> dict[str, Any]:
    return {
        "task": "x6b-upgrades-e3",
        "preregistration": "docs/preregistration/x6b-upgrades-e3.md",
        "generator": "agentguard/bench/generate.py",
        "simulator_tag": "x1-frozen",
        "held_out_variants": cfg["held_out_variants"],
        "splits": {n: manifest_entry(fresh_split(cfg, n)) for n in SPLITS},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    cfg = load_config(args.config)
    out = ROOT / cfg["manifest"]
    man = manifest(cfg)
    if args.check:
        same = json.loads(out.read_text()) == man
        print(f"x6b_splits: {'matches' if same else 'DIFFERS FROM'} {out}")
        return 0 if same else 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
    hashes = {n: man["splits"][n]["stream_hash"][:12] for n in SPLITS}
    print(f"x6b_splits: wrote {out} {hashes}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
