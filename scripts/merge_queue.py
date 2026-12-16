#!/usr/bin/env python3
"""Local merge queue: the only thing that merges into main.

Merges finished task branches into local `main` after verifying, independently of the worker:
  1. the branch name is agent/<worker>/<task> and the task is on main's board
  2. the task status at the branch tip is `done` (or `blocked` for `<task>-blocked` branches)
  3. every changed file is inside that worker's ownership (computed against main's board)
  4. results/gates/<task>.json passes and matches the tip (only bookkeeping changed since)
  5. the merge is conflict-free (git merge-tree); the merge commit is built before anything runs
  6. unless --no-rerun: the gate is re-run on that merge commit in a clean detached worktree, so a
     branch that is behind main is tested together with main (REQ-15). With --no-rerun, a branch
     behind main is accepted only if main's newer commits leave the task's paths alone
  7. main moves to exactly that commit by compare-and-swap; if main moved meanwhile, the branch
     waits for the next pass (and is checked again against the new main)
Rejections are logged to .agents/logs/merge_queue.log and printed; nothing is ever force-pushed.

  scripts/merge_queue.py --once            one pass (the integrator runs this each loop)
  scripts/merge_queue.py --watch 30        keep running, one pass every 30 s (leave in a terminal)

`main` must not be checked out in any worktree (the queue moves the ref directly). Use
`git switch --detach main` in the main checkout. This queue is the only thing that merges: after
each merge it pushes main to origin (unless --no-push), so GitHub's checks run on the real main.
Until a push succeeds (see scripts/sync_remote.sh), GitHub checks are informational only.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agentlib as al
import check_ownership as co


def log(root: Path, msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}"
    print(f"merge_queue: {msg}")
    p = root / ".agents" / "logs" / "merge_queue.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a") as fh:
        fh.write(line + "\n")


def show(root: Path, ref: str, path: str) -> str | None:
    r = subprocess.run(["git", "show", f"{ref}:{path}"], cwd=root, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def is_ancestor(root: Path, a: str, b: str) -> bool:
    return (
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", a, b], cwd=root, capture_output=True
        ).returncode
        == 0
    )


def main_checked_out(root: Path) -> str | None:
    out = al.git("worktree", "list", "--porcelain", root=root)
    path = None
    for line in out.splitlines():
        if line.startswith("worktree "):
            path = line.split(" ", 1)[1]
        if line.strip() == "branch refs/heads/main":
            return path
    return None


def verify(
    root: Path, branch: str, main: str, allow_board_from_cursor: bool = False
) -> tuple[str | None, str | None, list[str]]:
    """Return (task, worker, problems)."""
    parsed = al.parse_branch(branch)
    if not parsed:
        return None, None, [f"{branch} is not agent/<worker>/<task>"]
    worker, task = parsed
    status_only = task.endswith("-blocked")
    base = task[: -len("-blocked")] if status_only else task
    board_text = show(root, main, ".agents/board.json")
    if board_text is None:
        return base, worker, ["main has no .agents/board.json"]
    board = json.loads(board_text)
    t = al.tasks_by_id(board).get(base)
    if t is None and worker == "cursor" and allow_board_from_cursor:
        # Opt-in (--integrator-board), used only by the integrator's own invocation: the integrator owns
        # board.json, so a cursor branch may introduce the task it implements. Off by default.
        branch_board = show(root, branch, ".agents/board.json")
        if branch_board is not None:
            board = json.loads(branch_board)
            t = al.tasks_by_id(board).get(base)
    if t is None:
        return base, worker, [f"task {base} is not on main's board"]
    st_text = show(root, branch, f".agents/status/{base}.json")
    status = json.loads(st_text)["status"] if st_text else "missing"
    want = "blocked" if status_only else "done"
    if status != want:
        return base, worker, [f"in progress: status at tip is '{status}'"]
    problems: list[str] = []
    if t["owner"] != worker:
        problems.append(f"task {base} is owned by {t['owner']}, not {worker}")
    files = al.git(
        "diff", "--name-only", "--no-renames", f"{main}...{branch}", root=root
    ).splitlines()
    problems += co.check([f for f in files if f], branch, board, False)
    if status_only:  # a blocked-status branch carries no gate evidence; ownership is the check
        return base, worker, problems
    gate_text = show(root, branch, f"results/gates/{task}.json")
    if gate_text is None:
        problems.append(f"no results/gates/{task}.json at tip")
    else:
        g = json.loads(gate_text)
        if g.get("passed") is not True:
            problems.append("gate record did not pass")
        sha = g.get("sha", "")
        if not sha or not is_ancestor(root, sha, branch):
            problems.append(f"gate sha {sha[:10]} is not in the branch history")
        else:
            moved = al.git(
                "diff", "--name-only", "--no-renames", f"{sha}..{branch}", root=root
            ).splitlines()
            code = al.non_bookkeeping([m for m in moved if m])
            if code:
                problems.append(f"code changed after the gate passed: {code[:5]}")
    return base, worker, problems


def link_local_data(root: Path, wt: Path) -> None:
    """The licence-restricted datasets (data/raw, gitignored, pinned in data/manifest.json) live only in
    the owner's checkout. Show them to the clean gate worktree read-only by symlink, so a real-data task
    is reproduced on the same bytes the pinned checksums describe. Never copied, never committed."""
    raw = root / "data" / "raw"
    target = wt / "data" / "raw"
    if raw.is_dir() and not target.exists() and not target.is_symlink():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(raw.resolve(), target_is_directory=True)


def rerun_gate(root: Path, commit: str, branch: str, task: str, main: str) -> str | None:
    """Run the task's gate on ``commit`` (the prepared merge) in a clean detached worktree."""
    tmp = Path(tempfile.mkdtemp(prefix="mq-"))
    try:
        al.git("worktree", "add", "--detach", str(tmp / "wt"), commit, root=root)
        wt = tmp / "wt"
        link_local_data(root, wt)
        r = subprocess.run(
            [sys.executable, "scripts/run_gate.py", task],
            cwd=wt,
            capture_output=True,
            text=True,
            env={
                **os.environ,
                "AGENT_GATE_BASE": main,
                "GITHUB_HEAD_REF": branch,
                "PYTHONPATH": str(wt),
            },
        )
        return None if r.returncode == 0 else "\n".join((r.stdout + r.stderr).splitlines()[-12:])
    finally:
        subprocess.run(
            ["git", "worktree", "remove", "--force", str(tmp / "wt")], cwd=root, capture_output=True
        )
        shutil.rmtree(tmp, ignore_errors=True)


def prepare_merge(root: Path, branch: str, main_sha: str) -> tuple[str | None, str | None]:
    """Build (but do not land) the merge commit of ``branch`` into ``main_sha``: (commit, error)."""
    r = subprocess.run(
        ["git", "merge-tree", "--write-tree", main_sha, branch],
        cwd=root,
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return None, "merge conflict (bring the branch up to date with scripts/agent_sync)"
    tree = r.stdout.strip().splitlines()[0]
    commit = al.git(
        "commit-tree",
        tree,
        "-p",
        main_sha,
        "-p",
        branch,
        "-m",
        f"Merge {branch} (verified by merge_queue)",
        root=root,
    )
    return commit, None


def land(root: Path, commit: str, main_sha: str) -> bool:
    """Move main to ``commit`` only if main is still ``main_sha`` (compare-and-swap)."""
    r = subprocess.run(
        ["git", "update-ref", "refs/heads/main", commit, main_sha], cwd=root, capture_output=True
    )
    return r.returncode == 0


def push_main(root: Path) -> str | None:
    """Push main after a merge so GitHub sees the same main (one source of truth). Never forced; a
    failure (no remote, no access, origin moved) leaves the local merge in place and is reported."""
    if not al.has_remote(root):
        return "no origin remote"
    try:
        r = subprocess.run(
            ["git", "push", "--quiet", "origin", "main:main"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return "push timed out"
    return None if r.returncode == 0 else (r.stderr.strip().splitlines() or ["push failed"])[-1]


def one_pass(
    root: Path, rerun: bool = True, integrator_board: bool = False, push: bool = True
) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"merged": [], "rejected": [], "skipped": []}
    holder = main_checked_out(root)
    if holder:
        log(
            root, f"refusing: main is checked out in {holder}; run `git switch --detach main` there"
        )
        out["skipped"].append("*")
        return out
    # oldest first, so dependent tasks merge in order
    refs = al.git(
        "for-each-ref",
        "--sort=committerdate",
        "--format=%(refname:short)",
        "refs/heads/agent/",
        root=root,
    ).splitlines()
    for branch in refs:
        main = al.git(
            "rev-parse", "main", root=root
        )  # the exact main this branch is checked against
        if is_ancestor(root, branch, main):
            continue
        task, _worker, problems = verify(root, branch, main, integrator_board)
        if task is None:
            out["skipped"].append(branch)
            continue
        if len(problems) == 1 and problems[0].startswith("in progress"):
            out["skipped"].append(branch)  # still in progress
            continue
        commit = None
        if not problems:
            commit, err = prepare_merge(root, branch, main)
            if err:
                problems.append(err)
        if not problems and not rerun and not is_ancestor(root, main, branch):
            board = json.loads(show(root, main, ".agents/board.json") or "{}")
            t = al.tasks_by_id(board).get(task) if board else None
            if t is None and integrator_board:
                board = json.loads(show(root, branch, ".agents/board.json") or "{}")
                t = al.tasks_by_id(board).get(task) if board else None
            if t is not None:
                problems += al.main_moved_elsewhere(t, board, main, branch, root=root)
        if not problems and rerun:
            gate_task = al.parse_branch(branch)[1]
            err = rerun_gate(root, commit, branch, gate_task, main)
            if err:
                problems.append("independent gate re-run on the merge failed:\n" + err)
        if problems:
            log(root, f"REJECT {branch}: " + "; ".join(problems))
            out["rejected"].append(branch)
            continue
        if not land(root, commit, main):
            log(root, f"WAIT {branch}: main moved during the check; it is checked again next pass")
            out["skipped"].append(branch)
            continue
        log(root, f"MERGED {branch} -> main ({commit[:7]})")
        out["merged"].append(branch)
        if push:
            perr = push_main(root)
            if perr:
                log(
                    root,
                    f"main not pushed ({perr}); GitHub checks are informational until it is",
                )
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--once", action="store_true")
    g.add_argument("--watch", type=int, metavar="SECONDS")
    ap.add_argument(
        "--integrator-board",
        action="store_true",
        help="let agent/cursor/* branches introduce their own task on the board (integrator use only)",
    )
    ap.add_argument("--no-rerun", action="store_true", help="skip the independent gate re-run")
    ap.add_argument("--no-push", action="store_true", help="do not push main after a merge")
    args = ap.parse_args(argv)
    root = al.ROOT
    if args.once:
        res = one_pass(
            root,
            rerun=not args.no_rerun,
            integrator_board=args.integrator_board,
            push=not args.no_push,
        )
        print(json.dumps(res))
        return 0
    while not al.stop_requested(root):
        one_pass(
            root,
            rerun=not args.no_rerun,
            integrator_board=args.integrator_board,
            push=not args.no_push,
        )
        time.sleep(args.watch)
    return 0


if __name__ == "__main__":
    sys.exit(main())
