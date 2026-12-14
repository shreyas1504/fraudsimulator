#!/usr/bin/env python3
"""Fetch / verify third-party datasets. No credentials are ever required.

Kaggle datasets (ULB creditcard, PaySim) are license-restricted and need a Kaggle login,
so this project NEVER redistributes them and NEVER requires a token:

  python scripts/download_data.py status            # what is present / verified
  python scripts/download_data.py verify ulb        # size + rows + sha256 (exit 0/1/2)
  python scripts/download_data.py pin ulb           # record the sha256 of YOUR verified download
  python scripts/download_data.py fetch ulb --from ~/Downloads/creditcard.csv
  python scripts/download_data.py fetch ulb         # uses the kaggle CLI only if you already have it set up

Exit codes: 0 ok / unpinned-but-consistent, 1 mismatch (tampered or wrong file), 2 missing.
Simulated data (our own) never needs this script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data" / "manifest.json"


@dataclass
class Verification:
    status: str  # ok | unpinned | mismatch | missing
    detail: str = ""


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while block := fh.read(chunk):
            h.update(block)
    return h.hexdigest()


def count_rows(path: Path) -> int:
    """Data rows, excluding the header line."""
    with path.open("rb") as fh:
        n = sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 20), b""))
    return max(n - 1, 0)


def verify_file(
    path: Path,
    sha256: str | None = None,
    size_bytes: int | None = None,
    rows: int | None = None,
) -> Verification:
    path = Path(path)
    if not path.exists():
        return Verification("missing", f"{path} not found")
    if size_bytes is not None and path.stat().st_size != size_bytes:
        return Verification("mismatch", f"size {path.stat().st_size} != {size_bytes}")
    if rows is not None:
        got = count_rows(path)
        if got != rows:
            return Verification("mismatch", f"rows {got} != {rows}")
    if sha256 is None:
        return Verification("unpinned", "size/rows consistent; run `pin` to record the sha256")
    got_sha = sha256_file(path)
    if got_sha != sha256:
        return Verification("mismatch", f"sha256 {got_sha[:12]}... != {sha256[:12]}...")
    return Verification("ok", f"sha256 {got_sha[:12]}...")


def load_manifest(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def resolve(manifest_path: Path, entry: dict) -> Path:
    p = Path(entry["file"])
    return p if p.is_absolute() else ROOT / p


def cmd_verify(manifest_path: Path, names: list[str]) -> int:
    datasets = load_manifest(manifest_path)["datasets"]
    worst = 0
    for name in names or datasets:
        e = datasets[name]
        res = verify_file(
            resolve(manifest_path, e), e.get("sha256"), e.get("size_bytes"), e.get("rows")
        )
        print(f"{name}: {res.status.upper()}  {res.detail}")
        worst = max(worst, {"ok": 0, "unpinned": 0, "mismatch": 1, "missing": 2}[res.status])
    return worst


def cmd_pin(manifest_path: Path, names: list[str]) -> int:
    manifest = load_manifest(manifest_path)
    for name in names:
        e = manifest["datasets"][name]
        path = resolve(manifest_path, e)
        res = verify_file(path, None, e.get("size_bytes"), e.get("rows"))
        if res.status in {"missing", "mismatch"}:
            print(f"{name}: refusing to pin: {res.status} {res.detail}")
            return 2 if res.status == "missing" else 1
        e["sha256"] = sha256_file(path)
        e["size_bytes"] = path.stat().st_size
        print(f"{name}: pinned sha256 {e['sha256']}")
    Path(manifest_path).write_text(json.dumps(manifest, indent=2) + "\n")
    return 0


def cmd_fetch(manifest_path: Path, name: str, src: str | None) -> int:
    e = load_manifest(manifest_path)["datasets"][name]
    dest = resolve(manifest_path, e)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src:
        shutil.copyfile(src, dest)
    elif shutil.which("kaggle") and e.get("kaggle_slug"):
        # Only if the user already configured the Kaggle CLI themselves; we never ask for keys.
        r = subprocess.run(
            [
                "kaggle",
                "datasets",
                "download",
                "-d",
                e["kaggle_slug"],
                "-p",
                str(dest.parent),
                "--unzip",
            ]
        )
        if r.returncode:
            print("kaggle CLI failed; download manually (see instructions below)")
    if not dest.exists():
        print(f"{name}: not present. Download it yourself (free Kaggle login), then:")
        print(f"  1. open {e['page']}")
        print(f"  2. save the CSV as {dest}")
        print(f"  3. python scripts/download_data.py verify {name}  &&  ... pin {name}")
        return 2
    return cmd_verify(manifest_path, [name])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("verify", "pin", "status"):
        p = sub.add_parser(c)
        p.add_argument("names", nargs="*")
    p = sub.add_parser("fetch")
    p.add_argument("name")
    p.add_argument("--from", dest="src")
    args = ap.parse_args(argv)
    mp = Path(args.manifest)
    if args.cmd in ("verify", "status"):
        return cmd_verify(mp, args.names)
    if args.cmd == "pin":
        return cmd_pin(mp, args.names or list(load_manifest(mp)["datasets"]))
    return cmd_fetch(mp, args.name, args.src)


if __name__ == "__main__":
    sys.exit(main())
