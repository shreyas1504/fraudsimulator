#!/usr/bin/env python3
"""Validate results JSON files.

check_results.py [--require-clean] FILE...
                                envelope valid, provenance present, pre-registration committed
                                before the results were created; --require-clean also refuses
                                results produced from a dirty tree (provenance git_dirty)
check_results.py --hash FILE    print the determinism hash (see contracts.results.results_hash)
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts import results  # noqa: E402


def _frozen_part(text: str) -> str:
    """A pre-registration without its ``## Result`` section (filling that in is allowed)."""
    return re.split(r"^##\s+Result\b", text, maxsplit=1, flags=re.M | re.I)[0]


def prereg_commit_time(rel: str, root: Path | None = None) -> float | None:
    """When the pre-registration last changed *outside* its Result section (None: not committed).

    Filling in ``## Result`` after the run is the point of the file, so it does not count as moving
    the goalposts; any edit above it does.
    """
    root = root or ROOT
    log = subprocess.run(
        ["git", "log", "--format=%H %ct", "--", rel], cwd=root, capture_output=True, text=True
    ).stdout.split("\n")
    commits = [line.split() for line in log if line.strip()]  # newest first
    if not commits:
        return None

    def frozen(sha: str) -> str:
        shown = subprocess.run(
            ["git", "show", f"{sha}:{rel}"], cwd=root, capture_output=True, text=True
        )
        return _frozen_part(shown.stdout) if shown.returncode == 0 else ""

    for i, (sha, ts) in enumerate(commits):
        older = frozen(commits[i + 1][0]) if i + 1 < len(commits) else None
        if older is None or frozen(sha) != older:
            return float(ts)
    return float(commits[-1][1])


def is_shallow(root: Path | None = None) -> bool:
    r = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=root or ROOT,
        capture_output=True,
        text=True,
    )
    return r.stdout.strip() == "true"


def check_file(path: Path, require_clean: bool = False) -> list[str]:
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
    if require_clean and prov.get("git_dirty") is not False:
        problems.append(
            f"{path}: produced from a dirty tree (git_dirty is not false); commit the code, then re-run "
            "the experiment from that clean commit"
        )
    prereg = env.get("preregistration")
    if prereg:
        if not (ROOT / prereg).exists():
            problems.append(f"{path}: preregistration {prereg} does not exist")
        elif is_shallow(ROOT):
            problems.append(
                f"{path}: cannot check that {prereg} was committed before the results: this clone is "
                "shallow (only part of the git history). Fetch the full history: `git fetch --unshallow`, "
                "or `fetch-depth: 0` in actions/checkout"
            )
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
    require_clean = "--require-clean" in argv
    argv = [a for a in argv if a != "--require-clean"]
    problems = [msg for f in argv for msg in check_file(Path(f), require_clean)]
    for p in problems:
        print(f"check_results: {p}", file=sys.stderr)
    return 1 if problems or not argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
