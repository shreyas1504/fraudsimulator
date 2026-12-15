"""AgentPay-Bench generator: the X3 splits from the frozen X1 simulator.

``python -m agentguard.bench.generate --out DIR`` writes ``dev.jsonl.gz``, ``cal.jsonl.gz`` and
``eval.jsonl.gz`` (one session per line, labels included under ``ground_truth``) and
``MANIFEST.json`` (seeds, counts and a sha256 stream hash per split). ``--check MANIFEST``
regenerates and compares hashes instead, so a fresh clone can confirm it has the released data.

Each split is its own simulated world, seeded from the master seed and the split name, so
splits share no users, keys or sessions. Benign and attack sessions are interleaved in a
seeded order, so every split is one realistic stream in event-time order.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from agentguard.sim import Simulator, load_config
from agentguard.sim.session import Session, Submission, stream_hash
from agentguard.sim.world import derive_seed
from contracts.canonical import canonical_json
from contracts.events import ATTACK_TYPES

ROOT = Path(__file__).resolve().parents[2]
EVAL_CONFIG_PATH = ROOT / "configs" / "agentguard" / "eval.yaml"
SPLITS = ("dev", "cal", "eval")


def load_eval_config(path: str | Path | None = None) -> dict[str, Any]:
    return yaml.safe_load(Path(path or EVAL_CONFIG_PATH).read_text())


@dataclass(frozen=True)
class SplitSpec:
    name: str
    benign: int
    attacks_per_type: int
    variants: tuple[int, ...]


def split_specs(cfg: dict[str, Any]) -> dict[str, SplitSpec]:
    return {
        n: SplitSpec(n, int(s["benign"]), int(s["attacks_per_type"]), tuple(s["variants"]))
        for n, s in cfg["splits"].items()
    }


def split_seed(master_seed: int, split: str) -> int:
    return int.from_bytes(derive_seed(master_seed, "agentpay-bench", split)[:8], "big")


@dataclass(frozen=True)
class Payment:
    """One submitted cart in a split's stream, with its label."""

    session: Session
    index: int
    submission: Submission

    @property
    def label(self) -> str:
        if not self.session.is_attack:
            return "benign"
        return "fraud" if self.submission.event.ground_truth["is_fraud"] else "setup"

    @property
    def ts(self) -> float:
        return float(self.submission.event.event_ts)


@dataclass
class BenchSplit:
    spec: SplitSpec
    seed: int
    sim: Simulator
    sessions: list[Session] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.spec.name

    @property
    def key_registry(self) -> dict[str, bytes]:
        return self.sim.key_registry

    @property
    def key_owners(self) -> dict[str, str]:
        return {u.keypair.key_id: u.user_id for u in self.sim.users.values()}

    def payments(self) -> list[Payment]:
        """Every submission, in global event-time order (ties keep generation order)."""
        out = [Payment(s, i, sub) for s in self.sessions for i, sub in enumerate(s.submissions)]
        order = sorted(range(len(out)), key=lambda k: (out[k].ts, k))
        return [out[k] for k in order]

    def hash(self) -> str:
        return stream_hash(self.sessions)


def generate_split(
    spec: SplitSpec, master_seed: int, sim_config=None, *, seed: int | None = None
) -> BenchSplit:
    """One split; its simulator seed is derived from ``master_seed`` and the split name unless
    ``seed`` is given (X6's fresh C2/E2 splits use explicit seeds >= 9000)."""
    seed = split_seed(master_seed, spec.name) if seed is None else int(seed)
    sim = Simulator(sim_config or load_config(), seed=seed)
    schedule: list[str | None] = [None] * spec.benign
    for t in ATTACK_TYPES:
        schedule += [t] * spec.attacks_per_type
    random.Random(seed).shuffle(schedule)
    split = BenchSplit(spec, seed, sim)
    for kind in schedule:
        if kind is None:
            split.sessions += sim.generate(1, benign_only=True)
        else:
            split.sessions += sim.generate(1, attack_type=kind, variants=spec.variants)
    return split


def manifest_entry(split: BenchSplit) -> dict[str, Any]:
    by_type: dict[str, int] = {}
    by_variant: dict[str, int] = {}
    labels: dict[str, int] = {"benign": 0, "fraud": 0, "setup": 0}
    for s in split.sessions:
        k = s.attack_type or "benign"
        by_type[k] = by_type.get(k, 0) + 1
        if s.variant is not None:
            by_variant[str(s.variant)] = by_variant.get(str(s.variant), 0) + 1
    for p in split.payments():
        labels[p.label] += 1
    return {
        "seed": split.seed,
        "sessions": len(split.sessions),
        "payments": labels,
        "by_type": dict(sorted(by_type.items())),
        "by_variant": dict(sorted(by_variant.items())),
        "variants": list(split.spec.variants),
        "stream_hash": split.hash(),
    }


def write_split(split: BenchSplit, out: Path) -> Path:
    path = out / f"{split.name}.jsonl.gz"
    with gzip.GzipFile(path, "wb", mtime=0) as f:
        for s in split.sessions:
            f.write(canonical_json(s.to_dict()) + b"\n")
    return path


def read_split(path: str | Path) -> list[dict[str, Any]]:
    with gzip.open(path, "rt") as f:
        return [json.loads(line) for line in f]


def build(cfg: dict[str, Any], splits: tuple[str, ...] = SPLITS) -> dict[str, BenchSplit]:
    specs = split_specs(cfg)
    return {n: generate_split(specs[n], int(cfg["master_seed"])) for n in splits}


def manifest(cfg: dict[str, Any], built: dict[str, BenchSplit]) -> dict[str, Any]:
    return {
        "name": "AgentPay-Bench",
        "generator": "agentguard/bench/generate.py",
        "simulator_tag": "x1-frozen",
        "master_seed": int(cfg["master_seed"]),
        "held_out_variants": list(cfg["held_out_variants"]),
        "splits": {n: manifest_entry(s) for n, s in built.items()},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", type=Path, default=EVAL_CONFIG_PATH)
    ap.add_argument("--out", type=Path, help="write the released dataset here")
    ap.add_argument("--check", type=Path, help="regenerate and compare with this MANIFEST.json")
    ap.add_argument("--splits", nargs="*", default=list(SPLITS))
    args = ap.parse_args(argv)
    cfg = load_eval_config(args.config)
    built = build(cfg, tuple(args.splits))
    man = manifest(cfg, built)
    if args.check:
        want = json.loads(args.check.read_text())["splits"]
        bad = [n for n in built if want[n]["stream_hash"] != man["splits"][n]["stream_hash"]]
        print("generate: " + ("MISMATCH " + ", ".join(bad) if bad else "all splits match"))
        return 1 if bad else 0
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for s in built.values():
            write_split(s, args.out)
        (args.out / "MANIFEST.json").write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")
        print(f"generate: wrote {', '.join(built)} to {args.out}")
    else:
        print(json.dumps(man, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
