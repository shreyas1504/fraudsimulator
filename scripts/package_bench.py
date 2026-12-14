#!/usr/bin/env python3
"""Package, verify and extend AgentPay-Bench v1.0.

    python scripts/package_bench.py build [--out dist/agentpay-bench-v1.0.0]
    python scripts/package_bench.py verify DIR
    python scripts/package_bench.py validate-pack PACK.py

``build`` regenerates the three frozen splits (simulator tag ``x1-frozen``, master seed in
``configs/agentguard/eval.yaml``) and writes a release directory: gzip JSONL data, the manifest,
the baseline decisions of the full firewall, the published scores they must reproduce, the dataset
card (with licence notice, checksums, honest limitations), ``LICENSE-DATA``, ``CITATION.cff``, the
attack-pack contribution guide with a worked example, and ``SHA256SUMS``. Same code and seed give
byte-identical files. Every number in the card is read from ``results/agentguard/x3_eval.json``.

``verify`` checks the checksums, that every split's stream hash matches ``MANIFEST.json``, and
that scoring the baseline decisions on the packaged eval split reproduces ``expected_scores.json``.

``validate-pack`` checks a contributed attack pack (see ``docs/bench/CONTRIBUTING_ATTACKS.md``).

Publishing to Hugging Face Datasets and Zenodo needs the owner's accounts; the exact steps are in
``.agents/DECISIONS_NEEDED.md`` (D-9).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import random
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agentguard.bench.generate import (  # noqa: E402
    SPLITS,
    build,
    load_eval_config,
    manifest,
    read_split,
    write_split,
)
from agentguard.bench.score import labels_from_sessions, read_decisions, score  # noqa: E402
from agentguard.sim import Simulator  # noqa: E402
from agentguard.sim.attacks import VARIANTS  # noqa: E402
from agentguard.sim.session import SessionBuilder  # noqa: E402
from contracts.canonical import canonical_json  # noqa: E402
from contracts.events import ATTACK_TAXONOMY, ATTACK_TYPES  # noqa: E402

VERSION = "1.0.0"
X3_RESULTS = ROOT / "results" / "agentguard" / "x3_eval.json"
BASELINE_SRC = ROOT / "results" / "agentguard" / "x3_eval_decisions_full.jsonl.gz"
BASELINE_NAME = "baseline/full_firewall_eval_decisions.jsonl.gz"
CARD_TEMPLATE = ROOT / "docs" / "bench" / "dataset_card.template.md"
GUIDE = ROOT / "docs" / "bench" / "CONTRIBUTING_ATTACKS.md"
EXAMPLE = ROOT / "docs" / "bench" / "example_pack" / "ghost_addon.py"
PROVENANCE_KEYS = ("git_sha", "config_hash", "data_hash", "seed")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _x3() -> dict[str, Any]:
    return json.loads(X3_RESULTS.read_text())


def _f(x: float) -> str:
    return f"{x:.4f}"


# ---------------------------------------------------------------------------------- the card
def _per_attack_table(m: dict[str, Any]) -> str:
    rows = ["| Attack type | Catch rate | Sessions |", "| --- | --- | --- |"]
    for kind, row in m["per_attack_catch_rate"]["value"].items():
        rows.append(f"| `{kind}` | {_f(row['value'])} | {row['n']:,} |")
    return "\n".join(rows)


def _split_table(man: dict[str, Any]) -> str:
    rows = [
        "| Split | Sessions | Benign payments | Fraud payments | Variants |",
        "|---|---|---|---|---|",
    ]
    for name, e in man["splits"].items():
        p = e["payments"]
        rows.append(
            f"| `{name}` | {e['sessions']:,} | {p['benign']:,} | {p['fraud']:,} | "
            f"{', '.join(map(str, e['variants']))} |"
        )
    return "\n".join(rows)


def _misses(m: dict[str, Any], cfg: dict[str, Any]) -> str:
    met = m["preregistered_thresholds_met"]["value"]
    lines = []
    if not met["north_star"]:
        lines.append(
            f"- **North star not met**: macro catch rate {_f(m['macro_catch_rate']['value'])} "
            f"against the pre-registered minimum {_f(cfg['north_star_min'])}. Almost all of the "
            "gap is `hijacked_credentials`, which the firewall essentially does not catch."
        )
    if not met["false_block"]:
        lines.append(
            f"- **False block threshold not met**: {_f(m['false_block_rate']['value'])} of benign "
            f"sessions had a payment declined, against the pre-registered maximum "
            f"{_f(cfg['false_block_max'])}."
        )
    friction = m["confirmations_per_1000"]["value"]
    if friction > cfg["friction_budget_per_1000"]:
        lines.append(
            f"- **Friction budget exceeded**: {_f(friction)} benign confirmations per 1,000 "
            f"payments against a budget of {_f(cfg['friction_budget_per_1000'])}."
        )
    return "\n".join(lines) or "- Every pre-registered threshold was met."


def _checksum_table(sums: dict[str, str]) -> str:
    rows = ["| File | SHA-256 |", "| --- | --- |"]
    rows += [f"| `{n}` | `{d}` |" for n, d in sums.items()]
    return "\n".join(rows)


def render_card(man: dict[str, Any], cfg: dict[str, Any], sums: dict[str, str]) -> str:
    m = _x3()["metrics"]
    macro = m["macro_catch_rate"]
    fill = {
        "version": VERSION,
        "split_table": _split_table(man),
        "master_seed": str(man["master_seed"]),
        "held_out": ", ".join(map(str, man["held_out_variants"])),
        "macro": _f(macro["value"]),
        "macro_low": _f(macro["ci_low"]),
        "macro_high": _f(macro["ci_high"]),
        "per_attack_table": _per_attack_table(m),
        "confirmations": _f(m["confirmations_per_1000"]["value"]),
        "false_block": _f(m["false_block_rate"]["value"]),
        "misses": _misses(m, cfg),
        "checksum_table": _checksum_table(sums),
    }
    text = CARD_TEMPLATE.read_text()
    for k, v in fill.items():
        text = text.replace("{{" + k + "}}", v)
    left = text.split("{{")[1:]
    if left:
        raise ValueError(f"unfilled placeholder in the dataset card: {left[0][:30]!r}")
    return text


# ---------------------------------------------------------------------------------- build
def expected_scores() -> dict[str, Any]:
    env = _x3()
    m = env["metrics"]
    return {
        "source": "results/agentguard/x3_eval.json",
        "split": "eval",
        "decisions": BASELINE_NAME,
        "provenance": {k: env["provenance"][k] for k in PROVENANCE_KEYS},
        "macro_catch_rate": {k: m["macro_catch_rate"][k] for k in ("value", "ci_low", "ci_high")},
        "per_attack_catch_rate": {
            k: v["value"] for k, v in m["per_attack_catch_rate"]["value"].items()
        },
        "confirmations_per_1000": {"value": m["confirmations_per_1000"]["value"]},
        "false_block_rate": {"value": m["false_block_rate"]["value"]},
    }


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def build_release(out: Path, splits: tuple[str, ...] = SPLITS) -> Path:
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_eval_config()
    built = build(cfg, splits)
    man = manifest(cfg, built)
    (out / "data").mkdir()
    for s in built.values():
        write_split(s, out / "data")
    _write_json(out / "MANIFEST.json", man)
    (out / "baseline").mkdir()
    shutil.copyfile(BASELINE_SRC, out / BASELINE_NAME)
    _write_json(out / "expected_scores.json", expected_scores())
    shutil.copyfile(ROOT / "LICENSE-DATA", out / "LICENSE-DATA")
    shutil.copyfile(ROOT / "CITATION.cff", out / "CITATION.cff")
    shutil.copyfile(GUIDE, out / "CONTRIBUTING_ATTACKS.md")
    (out / "example_pack").mkdir()
    shutil.copyfile(EXAMPLE, out / "example_pack" / "ghost_addon.py")

    data_sums = {f"data/{n}.jsonl.gz": sha256_file(out / "data" / f"{n}.jsonl.gz") for n in built}
    (out / "README.md").write_text(render_card(man, cfg, data_sums))
    write_sums(out)
    return out


def write_sums(out: Path) -> None:
    lines = []
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.name != "SHA256SUMS":
            lines.append(f"{sha256_file(p)}  {p.relative_to(out).as_posix()}")
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------------- verify
def _stream_hash(path: Path) -> str:
    with gzip.open(path, "rb") as f:
        lines = f.read().split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    return hashlib.sha256(b"\n".join(lines)).hexdigest()


def verify_release(out: Path) -> list[str]:
    """Every problem found; an empty list means the release is intact and reproduces."""
    out = Path(out)
    problems: list[str] = []
    sums_file = out / "SHA256SUMS"
    if not sums_file.is_file():
        return ["SHA256SUMS is missing"]
    listed: dict[str, str] = {}
    for line in sums_file.read_text().splitlines():
        digest, _, name = line.partition("  ")
        listed[name] = digest
    for name, digest in listed.items():
        path = out / name
        if not path.is_file():
            problems.append(f"{name}: listed in SHA256SUMS but missing")
        elif sha256_file(path) != digest:
            problems.append(f"{name}: checksum mismatch")
    present = {
        p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file() and p != sums_file
    }
    problems += [f"{n}: present but not in SHA256SUMS" for n in sorted(present - set(listed))]

    man_path = out / "MANIFEST.json"
    if man_path.is_file():
        for split, entry in json.loads(man_path.read_text())["splits"].items():
            data = out / "data" / f"{split}.jsonl.gz"
            if not data.is_file():
                continue
            try:
                same = _stream_hash(data) == entry["stream_hash"]
            except (OSError, EOFError, ValueError) as exc:  # corrupt gzip: a finding, not a crash
                problems.append(f"data/{split}.jsonl.gz: unreadable ({type(exc).__name__})")
                continue
            if not same:
                problems.append(f"data/{split}.jsonl.gz: stream hash differs from MANIFEST.json")

    eval_path, dec_path = out / "data" / "eval.jsonl.gz", out / BASELINE_NAME
    exp_path = out / "expected_scores.json"
    if eval_path.is_file() and dec_path.is_file() and exp_path.is_file():
        try:
            problems += _score_problems(eval_path, dec_path, json.loads(exp_path.read_text()))
        except Exception as exc:  # corrupt data is a finding, not a crash
            problems.append(f"scoring failed: {type(exc).__name__}: {exc}")
    return problems


def _score_problems(eval_path: Path, dec_path: Path, exp: dict[str, Any]) -> list[str]:
    cfg = load_eval_config()
    bs = cfg["bootstrap"]
    got = score(
        labels_from_sessions(read_split(eval_path)),
        read_decisions(dec_path),
        held_out=cfg["held_out_variants"],
        resamples=bs["resamples"],
        seed=bs["seed"],
        level=bs["level"],
    )
    checks: list[tuple[str, float, float]] = []
    for k in ("value", "ci_low", "ci_high"):
        checks.append(
            (f"macro_catch_rate.{k}", got["macro_catch_rate"][k], exp["macro_catch_rate"][k])
        )
    for kind, want in exp["per_attack_catch_rate"].items():
        checks.append((f"per_attack_catch_rate.{kind}", got["per_attack"][kind]["value"], want))
    checks.append(
        (
            "confirmations_per_1000",
            got["confirmations_per_1000"]["value"],
            exp["confirmations_per_1000"]["value"],
        )
    )
    checks.append(
        ("false_block_rate", got["false_block_rate"]["value"], exp["false_block_rate"]["value"])
    )
    return [f"{n}: scored {g!r}, expected {w!r}" for n, g, w in checks if g != w]


# ---------------------------------------------------------------------------------- packs
def _load_pack(path: Path):
    spec = importlib.util.spec_from_file_location(f"_pack_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot import {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fingerprint(session) -> str:
    rows = [
        (e.agent_context.get("action") if e.agent_context else None, e.merchant_id, e.amount_cents)
        for e in session.events
    ]
    obs = [o["text"] for o in session.observations]
    carts = [s.cart.to_dict()["cart"] for s in session.submissions]
    return hashlib.sha256(canonical_json({"events": rows, "obs": obs, "carts": carts})).hexdigest()


def _session(mod, variant: int, seed: int):
    sim = Simulator(seed=seed)
    b = SessionBuilder(sim.world, random.Random(seed), "s-check", sim.clock)
    intent = mod.generate(b, variant, mod.PARAMS)
    return sim, b.build(intent, mod.ATTACK_TYPE, variant)


def validate_pack(path: Path) -> list[str]:
    """Problems with a contributed attack pack; an empty list means it is ready for a pull request."""
    path = Path(path)
    try:
        mod = _load_pack(path)
    except Exception as exc:
        return [f"cannot import {path.name}: {type(exc).__name__}: {exc}"]
    problems: list[str] = []
    for name, kind in (("ATTACK_TYPE", str), ("TAXONOMY", dict), ("PARAMS", dict)):
        if not isinstance(getattr(mod, name, None), kind):
            problems.append(f"missing declaration {name} (a {kind.__name__})")
    if not callable(getattr(mod, "generate", None)):
        problems.append("missing generate(b, variant, params)")
    if problems:
        return problems
    name = mod.ATTACK_TYPE
    if name in ATTACK_TYPES:
        return [f"ATTACK_TYPE {name!r} already exists in AgentPay-Bench; choose a new name"]
    if not name.isidentifier() or name != name.lower():
        problems.append("ATTACK_TYPE must be a lower_snake_case identifier")
    for key in ("owasp_llm", "mitre_atlas"):
        if not isinstance(mod.TAXONOMY.get(key), list):
            problems.append(f"TAXONOMY needs a list under {key!r}")
    if problems:
        return problems

    ATTACK_TAXONOMY[name] = {k: list(v) for k, v in mod.TAXONOMY.items()}
    try:
        prints: dict[int, str] = {}
        for variant in VARIANTS:
            try:
                sim, s1 = _session(mod, variant, seed=7)
                _, s2 = _session(mod, variant, seed=7)
            except Exception as exc:
                return [f"variant {variant}: generate raised {type(exc).__name__}: {exc}"]
            if s1.to_dict() != s2.to_dict():
                problems.append(f"variant {variant}: generation is not deterministic for a seed")
            if not any(sub.event.ground_truth["is_fraud"] for sub in s1.submissions):
                problems.append(
                    f"variant {variant}: no submitted payment is labelled fraud "
                    "(set b.fraud = True where the attack starts)"
                )
            if not s1.submissions:
                problems.append(f"variant {variant}: the session submits no payment")
            problems += _firewall_problems(sim, s1, variant)
            prints[variant] = _fingerprint(s1)
        if len(set(prints.values())) != len(prints):
            problems.append(
                "variants are not distinct: each of the variants must be a genuinely different "
                "pattern (same seed, different behaviour), not a re-seed"
            )
    finally:
        ATTACK_TAXONOMY.pop(name, None)
    return problems


def _firewall_problems(sim, session, variant: int) -> list[str]:
    from agentguard import Firewall, context_from_event

    fw = Firewall.default(
        keys=sim.key_registry,
        key_owners={u.keypair.key_id: u.user_id for u in sim.users.values()},
    )
    try:
        for sub in session.submissions:
            fw.check(
                session.intent,
                sub.cart,
                context_from_event(sub.observed_event(), session.observations),
            )
    except Exception as exc:
        return [f"variant {variant}: the firewall could not process the session: {exc}"]
    return []


# ---------------------------------------------------------------------------------- cli
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write the release directory")
    b.add_argument("--out", type=Path, default=ROOT / "dist" / f"agentpay-bench-v{VERSION}")
    v = sub.add_parser("verify", help="check a release directory")
    v.add_argument("dir", type=Path)
    p = sub.add_parser("validate-pack", help="check a contributed attack pack")
    p.add_argument("pack", type=Path)
    args = ap.parse_args(argv)

    if args.cmd == "build":
        out = build_release(args.out)
        print(f"package_bench: wrote {out}")
        return 0
    run: Callable[[Path], list[str]] = verify_release if args.cmd == "verify" else validate_pack
    problems = run(args.dir if args.cmd == "verify" else args.pack)
    for line in problems:
        print(f"FAIL {line}")
    print(f"package_bench {args.cmd}: " + ("ok" if not problems else f"{len(problems)} problem(s)"))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
