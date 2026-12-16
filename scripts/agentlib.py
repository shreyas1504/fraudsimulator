"""Shared helpers for the multi-agent operating system. Standard library only.

State model (all git-tracked, so a fresh session resumes with zero memory):
  .agents/board.json            static task graph + ownership globs (integrator-owned)
  .agents/status/<task>.json    dynamic status, one file per task => no merge conflicts
  .agents/handoff/<worker>.md   notes at the end of every task
  results/gates/<task>.json     gate evidence tied to a git SHA
A task counts as `done` for dependency purposes only when its status file says so on the
main ref (i.e. its PR merged).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

ROOT = Path(os.environ.get("AGENT_ROOT") or Path(__file__).resolve().parents[1])
WORKERS = ("cursor", "claude-a", "claude-b")
BRANCH_RE = re.compile(r"^agent/(cursor|claude-a|claude-b)/([A-Za-z0-9][A-Za-z0-9._-]*)$")
MAX_GATE_ATTEMPTS = 3
MAX_TASK_MINUTES = 90

# Paths any worker may touch for bookkeeping (further narrowed to the worker's own tasks/files).
BOOKKEEPING_GLOBS = [
    ".agents/status/**",
    ".agents/handoff/**",
    ".agents/requests.md",
    ".agents/DECISIONS_NEEDED.md",
    "results/gates/**",
]


# ----------------------------------------------------------------------------- git


def git(*args: str, root: Path | None = None, check: bool = True, strip: bool = True) -> str:
    r = subprocess.run(
        ["git", *args], cwd=root or ROOT, capture_output=True, text=True, check=False
    )
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout.strip() if strip else r.stdout


def head_sha(root: Path | None = None) -> str:
    return git("rev-parse", "HEAD", root=root)


def current_branch(root: Path | None = None) -> str:
    return git("rev-parse", "--abbrev-ref", "HEAD", root=root)


def has_remote(root: Path | None = None) -> bool:
    return bool(git("remote", root=root, check=False))


def _git_ok(*args: str, root: Path) -> bool:
    return subprocess.run(["git", *args], cwd=root, capture_output=True).returncode == 0


def main_ref(root: Path | None = None) -> str:
    """The ref that defines 'done': the later of origin/main and local main.

    Remote mode: origin/main is ahead (PRs merged on GitHub). Local mode (no push access yet, see
    scripts/sync_remote.sh): the local merge queue advances `main` and origin/main is stale."""
    forced = os.environ.get("AGENT_MAIN_REF")
    if forced:
        return forced
    r = root or ROOT
    has_origin = _git_ok("rev-parse", "--verify", "--quiet", "origin/main", root=r)
    has_main = _git_ok("rev-parse", "--verify", "--quiet", "main", root=r)
    if has_origin and has_main:
        # origin/main wins when it is at or ahead of main; otherwise main (ahead or diverged-local)
        return (
            "origin/main"
            if _git_ok("merge-base", "--is-ancestor", "main", "origin/main", root=r)
            else "main"
        )
    return "origin/main" if has_origin else "main" if has_main else "HEAD"


def fetch_main(root: Path | None = None) -> None:
    if has_remote(root):
        git("fetch", "origin", "main", "--quiet", root=root, check=False)


def stop_requested(root: Path | None = None) -> bool:
    """True if .agents/STOP exists in this tree or in the main checkout (shared by worktrees)."""
    r = root or ROOT
    if (r / ".agents" / "STOP").exists():
        return True
    common = git("rev-parse", "--git-common-dir", root=r, check=False)
    if common:
        main_tree = (r / common).resolve().parent
        return (main_tree / ".agents" / "STOP").exists()
    return False


def parse_branch(branch: str) -> tuple[str, str] | None:
    m = BRANCH_RE.match(branch)
    return (m.group(1), m.group(2)) if m else None


# ----------------------------------------------------------------------------- globs


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            out += ".*"
            i += 2
        elif c == "*":
            out += "[^/]*"
            i += 1
        elif c == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(c)
            i += 1
    return re.compile("^" + out + "$")


def matches(path: str, patterns: list[str]) -> bool:
    return any(glob_to_regex(p).match(path) for p in patterns)


# ----------------------------------------------------------------------------- board


def load_board(root: Path | None = None) -> dict[str, Any]:
    return json.loads(((root or ROOT) / ".agents" / "board.json").read_text())


def tasks_by_id(board: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {t["id"]: t for t in board["tasks"]}


def status_path(task: str, root: Path | None = None) -> Path:
    return (root or ROOT) / ".agents" / "status" / f"{task}.json"


def read_status(task: str, root: Path | None = None) -> dict[str, Any]:
    p = status_path(task, root)
    return json.loads(p.read_text()) if p.exists() else {"task": task, "status": "todo"}


def read_status_on_main(task: str, root: Path | None = None) -> dict[str, Any]:
    r = root or ROOT
    out = subprocess.run(
        ["git", "show", f"{main_ref(r)}:.agents/status/{task}.json"],
        cwd=r,
        capture_output=True,
        text=True,
    )
    return json.loads(out.stdout) if out.returncode == 0 else {"task": task, "status": "todo"}


def write_status(task: str, root: Path | None = None, **fields: Any) -> dict[str, Any]:
    st = read_status(task, root)
    st.update(fields)
    st["task"] = task
    st["updated_at"] = time.time()
    p = status_path(task, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=2, sort_keys=True) + "\n")
    return st


# ----------------------------------------------------------------------------- overlay (local only)


def overlay_path(worker: str, root: Path | None = None) -> Path:
    return (root or ROOT) / ".agents" / "workers" / f"{worker}.json"


def read_overlay(worker: str, root: Path | None = None) -> dict[str, Any]:
    p = overlay_path(worker, root)
    return json.loads(p.read_text()) if p.exists() else {"blocked": {}, "state": "unknown"}


def write_overlay(worker: str, root: Path | None = None, **fields: Any) -> None:
    ov = read_overlay(worker, root)
    ov.update(fields)
    ov["updated_at"] = time.time()
    p = overlay_path(worker, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(ov, indent=2, sort_keys=True) + "\n")


# ----------------------------------------------------------------------------- working tree


def dirty_files(root: Path | None = None) -> list[str]:
    """Paths with uncommitted changes (tracked or untracked), minus ignored files."""
    out = git("status", "--porcelain", "--untracked-files=all", root=root, strip=False)
    files = []
    for line in out.splitlines():
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ")[1]
        files.append(path.strip('"'))
    return files


def non_bookkeeping(files: list[str]) -> list[str]:
    return [f for f in files if not matches(f, BOOKKEEPING_GLOBS)]


def changed_since(sha: str, root: Path | None = None) -> list[str]:
    out = git("diff", "--name-only", "--no-renames", f"{sha}..HEAD", root=root)
    return [line for line in out.splitlines() if line]


def task_paths(task: dict[str, Any], board: dict[str, Any]) -> list[str]:
    """What a task's gate depends on directly: the card's files plus everything its owner owns."""
    return [*task.get("files", []), *board["ownership"].get(task["owner"], [])]


def main_moved_elsewhere(
    task: dict[str, Any],
    board: dict[str, Any],
    ref: str,
    tip: str = "HEAD",
    root: Path | None = None,
) -> list[str]:
    """Why a gate run before ``ref`` moved cannot stand for ``tip`` (empty: it can, see REQ-15).

    It can when the merge is clean and none of ``ref``'s new commits (since the merge base) touch a
    non-bookkeeping file in the task's paths. The merge queue still re-runs the gate on the merge."""
    r = root or ROOT
    base = git("merge-base", ref, tip, root=r)
    moved = non_bookkeeping(
        [
            f
            for f in git(
                "diff", "--name-only", "--no-renames", f"{base}..{ref}", root=r
            ).splitlines()
            if f
        ]
    )
    problems = []
    touched = [f for f in moved if matches(f, task_paths(task, board))]
    if touched:
        problems.append(f"main changed the task's own paths since the branch point: {touched[:5]}")
    clean = subprocess.run(
        ["git", "merge-tree", "--write-tree", ref, tip], cwd=r, capture_output=True, text=True
    )
    if clean.returncode != 0:
        problems.append("the branch does not merge cleanly into main")
    return problems


# ----------------------------------------------------------------------------- tasks


def deps_done(task: dict[str, Any], root: Path | None = None) -> tuple[bool, list[str]]:
    missing = [
        d
        for d in task.get("depends_on", [])
        if read_status_on_main(d, root).get("status") != "done"
    ]
    return (not missing, missing)


def next_task(worker: str, root: Path | None = None) -> tuple[str | None, dict[str, Any]]:
    """Return (task_id | None, info). info explains idleness: waiting_on, pending_merge."""
    r = root or ROOT
    board = load_board(r)
    overlay = read_overlay(worker, r)
    own = sorted(
        (t for t in board["tasks"] if t["owner"] == worker),
        key=lambda t: (t.get("priority", 100), board["tasks"].index(t)),
    )
    info: dict[str, Any] = {"waiting_on": {}, "pending_merge": []}
    # 1. resume anything claimed in this working tree
    for t in own:
        if read_status(t["id"], r).get("status") == "claimed":
            return t["id"], info
    # 2. first claimable
    for t in own:
        tid = t["id"]
        local = read_status(tid, r).get("status")
        on_main = read_status_on_main(tid, r).get("status")
        if on_main in ("done", "blocked") or tid in overlay.get("blocked", {}):
            continue
        if local == "done":
            info["pending_merge"].append(tid)
            continue
        if local == "blocked":
            continue
        ok, missing = deps_done(t, r)
        if ok:
            return tid, info
        info["waiting_on"][tid] = missing
    return None, info
