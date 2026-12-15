#!/usr/bin/env python3
"""File-ownership check. Used by the pre-commit hook (--staged) and CI (--base).

Branch name `agent/<worker>/<task>` decides who is committing. Workers may only touch their own
paths (globs in .agents/board.json) plus bookkeeping files for their own tasks. The integrator
(cursor) may touch anything. A worker on any other branch (e.g. main) is refused when
AGENT_ROLE is set, so full-auto sessions cannot commit straight to main.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agentlib as al


def allowed_paths(worker: str, task: str, board: dict) -> list[str]:
    """Globs a worker may change on the branch for `task`."""
    tasks = al.tasks_by_id(board)
    base_task = task[: -len("-blocked")] if task.endswith("-blocked") else task
    owned = sorted(tid for tid, t in tasks.items() if t["owner"] == worker)
    globs = list(board["ownership"][worker])
    if worker == "cursor":
        return globs
    globs += [
        ".agents/requests.md",
        ".agents/DECISIONS_NEEDED.md",
        f".agents/handoff/{worker}.md",
        f".agents/handoff/drafts/{worker}/**",
        *(f".agents/status/{tid}.json" for tid in owned),
        *(f"results/gates/{tid}.json" for tid in owned),
    ]
    if base_task not in tasks:
        globs = [g for g in globs if not g.startswith(("results/gates/", ".agents/status/"))]
    return globs


def check(files: list[str], branch: str, board: dict, enforce_agent_branch: bool) -> list[str]:
    parsed = al.parse_branch(branch)
    if parsed is None:
        if enforce_agent_branch:
            return [
                f"branch '{branch}' is not agent/<worker>/<task>; workers never commit to other "
                "branches (run scripts/agent_claim)"
            ]
        return []
    worker, task = parsed
    base_task = task[: -len("-blocked")] if task.endswith("-blocked") else task
    if al.tasks_by_id(board).get(base_task) is None:
        return [f"branch task '{task}' is not on the board (.agents/board.json)"]
    allowed = allowed_paths(worker, task, board)
    owners = board["ownership"]
    problems = []
    for f in files:
        if al.matches(f, allowed):
            continue
        who = next(
            (w for w, globs in owners.items() if w != "cursor" and al.matches(f, globs)), None
        )
        owner = who or "cursor (shared/root surface)"
        problems.append(
            f"{f}: not allowed for {worker}; owned by {owner}. "
            "Put a request in .agents/requests.md instead."
        )
    return problems


def staged_files() -> list[str]:
    """Files this commit changes. In a merge commit (main merged into a pushed task branch) only the
    files that differ from the merged-in commit count: what main brings is main's, not the worker's."""
    merging = al.git("rev-parse", "--verify", "--quiet", "MERGE_HEAD", check=False)
    if merging:
        out = al.git("diff", "--cached", "--name-only", "--no-renames", "MERGE_HEAD")
        return [line for line in out.splitlines() if line]
    out = al.git("diff", "--cached", "--name-only", "--no-renames")
    return [line for line in out.splitlines() if line]


def files_vs_base(base: str) -> list[str]:
    out = al.git("diff", "--name-only", "--no-renames", f"{base}...HEAD", check=False)
    if not out and al.git("rev-parse", "--verify", "--quiet", base, check=False) == "":
        out = al.git("diff", "--name-only", "--no-renames", base, "HEAD", check=False)
    return [line for line in out.splitlines() if line]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--staged", action="store_true", help="check staged files (pre-commit)")
    ap.add_argument("--base", help="check files changed vs this base ref (CI)")
    ap.add_argument("--branch", help="branch name (default: current branch)")
    args = ap.parse_args(argv)
    board = al.load_board()
    branch = args.branch or al.current_branch()
    if args.staged:
        files = staged_files()
    elif args.base:
        files = files_vs_base(args.base)
    else:
        ap.error("pass --staged or --base <ref>")
    if not files:
        return 0
    enforce = bool(os.environ.get("AGENT_ROLE")) and args.staged
    if os.environ.get("AGENT_ROLE") and al.parse_branch(branch):
        worker = al.parse_branch(branch)[0]
        if worker != os.environ["AGENT_ROLE"]:
            print(
                f"ownership: AGENT_ROLE={os.environ['AGENT_ROLE']} on a {worker} branch",
                file=sys.stderr,
            )
            return 1
    problems = check(files, branch, board, enforce)
    for p in problems:
        print(f"ownership: {p}", file=sys.stderr)
    if problems:
        print(f"ownership: FAIL ({len(problems)} file(s)) on branch {branch}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
