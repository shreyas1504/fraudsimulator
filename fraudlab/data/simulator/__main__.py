"""``python -m fraudlab.data.simulator``: write simulated card events as JSON lines plus a summary.

    python -m fraudlab.data.simulator --seed 42 [--out data/cache/sim/events_seed42.jsonl]
                                      [--config configs/lab/simulator.yaml] [--set days=2 ...]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from contracts.results import config_hash
from fraudlab.data.simulator import ROOT, events_hash, load_config, simulate


def _parse_set(items: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items:
        key, _, raw = item.partition("=")
        if not key or not _:
            raise ValueError(f"--set expects key.path=value, got {item!r}")
        node = out
        *parents, leaf = key.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = yaml.safe_load(raw)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Simulate card payment_attempt events.")
    ap.add_argument("--config", default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    args = ap.parse_args(argv)

    cfg = load_config(args.config, _parse_set(args.set))
    seed = cfg["seed"] if args.seed is None else args.seed
    out = Path(args.out) if args.out else ROOT / "data" / "cache" / "sim" / f"events_seed{seed}.jsonl"
    sim = simulate(cfg, seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as fh:
        for e in sim.events:
            fh.write(json.dumps(e, sort_keys=True, separators=(",", ":")) + "\n")
    by = Counter(e["ground_truth"]["scenario"] for e in sim.events)
    summary = {
        "seed": seed,
        "events": len(sim.events),
        "fraud_events": sum(v for k, v in by.items() if k != "benign"),
        "by_scenario": dict(sorted(by.items())),
        "events_hash": events_hash(sim.events),
        "config_hash": config_hash(cfg),
    }
    out.with_suffix(".summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"simulator: {summary['events']} events ({summary['fraud_events']} fraud) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
