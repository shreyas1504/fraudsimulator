#!/usr/bin/env python3
"""Validate results JSON files.

check_results.py FILE...        envelope valid, provenance present, pre-registration committed
                                before the results were created
check_results.py --hash FILE    print the determinism hash (see contracts.results.results_hash)
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts import results  # noqa: E402


def prereg_commit_time(rel: str) -> float | None:
    out = subprocess.run(
        ["git", "log", "-1", "--format=%ct", "--", rel], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    return float(out) if out else None


def check_file(path: Path) -> list[str]:
    if not path.exists():
        return [f"{path}: missing (did the experiment run?)"]
    env = json.loads(path.read_text())
    try:
        results.validate_envelope(env)
    except Exception as e:  # jsonschema.ValidationError
        return [f"{path}: invalid envelope: {str(e).splitlines()[0]}"]
    problems = []
    prov = env["provenance"]
    if prov["git_sha"].endswith("nogit"):
        problems.append(f"{path}: no git SHA in provenance")
    prereg = env.get("preregistration")
    if prereg:
        if not (ROOT / prereg).exists():
            problems.append(f"{path}: preregistration {prereg} does not exist")
        else:
            ts = prereg_commit_time(prereg)
            if ts is None:
                problems.append(f"{path}: preregistration {prereg} is not committed")
            elif ts > env["created_at"] + 1:
                problems.append(
                    f"{path}: preregistration {prereg} was edited after the results were created "
                    "(goalposts moved)"
                )
    return problems


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "--hash":
        p = Path(argv[1])
        if not p.exists():
            print("")
            return 1
        print(results.results_hash(json.loads(p.read_text())))
        return 0
    problems = [msg for f in argv for msg in check_file(Path(f))]
    for p in problems:
        print(f"check_results: {p}", file=sys.stderr)
    return 1 if problems or not argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
