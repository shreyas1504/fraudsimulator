"""Implementation of agent_next / agent_claim / agent_done / agent_block / agent_board.

The extensionless scripts next to this file are thin wrappers so they can be run directly.
Every function takes `root` so tests can run them against a throwaway git repository.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import agentlib as al


class AgentError(Exception):
    """A rule was violated; the message says what to do instead."""


def _log(msg: str) -> None:
    print(msg, file=sys.stderr)


# ----------------------------------------------------------------------------- next


def cmd_next(worker: str, root: Path | None = None, wait: int = 0, as_json: bool = False) -> int:
    r = root or al.ROOT
    if worker not in al.WORKERS:
        raise AgentError(f"unknown worker '{worker}' (use one of {', '.join(al.WORKERS)})")
    if al.stop_requested(r):
        print("stop")
        return 0
    deadline = time.time() + wait
    while True:
        al.fetch_main(r)
        task, info = al.next_task(worker, r)
        if task or not (info["pending_merge"] and time.time() < deadline):
            break
        _log(f"agent_next: waiting for {info['pending_merge']} to merge to main ...")
        time.sleep(min(20, max(1, deadline - time.time())))
    if task:
        al.write_overlay(worker, r, state="working", task=task)
        print(json.dumps({"task": task}) if as_json else task)
        return 0
    reason = (
        "pending_merge" if info["pending_merge"] else "waiting" if info["waiting_on"] else "empty"
    )
    al.write_overlay(worker, r, state="idle", reason=reason, detail=info)
    print(json.dumps({"task": "idle", **info}) if as_json else "idle")
    for tid, missing in info["waiting_on"].items():
        _log(f"agent_next: {tid} waits for {', '.join(missing)} (not done on main)")
    for tid in info["pending_merge"]:
        _log(f"agent_next: {tid} is done on this branch but not merged to main yet")
    return 0


# ----------------------------------------------------------------------------- claim


def _check_role(owner: str) -> None:
    role = os.environ.get("AGENT_ROLE")
    if role and role != owner:
        raise AgentError(f"AGENT_ROLE={role} may not claim a task owned by {owner}")


def cmd_claim(task_id: str, root: Path | None = None, retry: bool = False) -> str:
    r = root or al.ROOT
    board = al.load_board(r)
    task = al.tasks_by_id(board).get(task_id)
    if task is None:
        raise AgentError(f"unknown task '{task_id}'")
    owner = task["owner"]
    _check_role(owner)
    al.fetch_main(r)
    main_status = al.read_status_on_main(task_id, r).get("status")
    if main_status == "done":
        raise AgentError(f"{task_id} is already done on main")
    if main_status == "blocked" and not retry:
        raise AgentError(
            f"{task_id} is blocked on main; pass --retry after the blocker is resolved"
        )
    ok, missing = al.deps_done(task, r)
    if not ok:
        raise AgentError(f"{task_id} depends on {missing}, which are not done on {al.main_ref(r)}")
    branch = f"agent/{owner}/{task_id}"
    exists = al.git("rev-parse", "--verify", "--quiet", branch, root=r, check=False)
    if al.current_branch(r) != branch:
        bad = al.non_bookkeeping(al.dirty_files(r))
        if bad:
            raise AgentError(
                f"working tree has uncommitted changes: {bad[:5]}; commit or stash first"
            )
        if exists:
            al.git("switch", branch, root=r)
        else:
            al.git("switch", "-c", branch, al.main_ref(r), root=r)
    st = al.read_status(task_id, r)
    if st.get("status") in ("claimed",):
        print(branch)
        return branch
    claims = int(st.get("claims", 0)) + 1
    al.write_status(
        task_id,
        r,
        status="claimed",
        owner=owner,
        branch=branch,
        claims=claims,
        claimed_at=time.time(),
        gate_attempts=0 if retry else st.get("gate_attempts", 0),
        blocked_reason=None,
    )
    al.git("add", f".agents/status/{task_id}.json", root=r)
    al.git("commit", "-q", "-m", f"chore(agents): claim {task_id}", root=r)
    ov = al.read_overlay(owner, r)
    ov.get("blocked", {}).pop(task_id, None)
    al.write_overlay(owner, r, state="working", task=task_id, blocked=ov.get("blocked", {}))
    print(branch)
    return branch


# ----------------------------------------------------------------------------- done


def gate_record_problems(task_id: str, root: Path) -> list[str]:
    path = root / "results" / "gates" / f"{task_id}.json"
    if not path.exists():
        return [f"{path.relative_to(root)} does not exist: run `make gate TASK={task_id}`"]
    rec = json.loads(path.read_text())
    problems: list[str] = []
    if rec.get("task") != task_id:
        problems.append("gate record is for a different task")
    if rec.get("passed") is not True:
        problems.append("gate record says the gate did not pass")
    sha = rec.get("sha", "")
    head = al.head_sha(root)
    if sha != head:
        try:
            changed = al.changed_since(sha, root)
        except RuntimeError:
            return [*problems, f"gate sha {sha[:10]} is unknown here; re-run the gate"]
        code = al.non_bookkeeping(changed)
        if code:
            problems.append(
                f"gate passed at {sha[:10]} but HEAD is {head[:10]}; changed since: {code[:5]}. "
                "Re-run `make gate`"
            )
    bad = al.non_bookkeeping(al.dirty_files(root))
    if bad:
        problems.append(f"uncommitted changes outside bookkeeping files: {bad[:5]}")
    return problems


def currency_problems(root: Path, task: dict | None = None) -> list[str]:
    """Ready to merge means main is an ancestor of the branch tip (docs/PLAN.md, "Working in parallel"),
    or main's newer commits leave the task's paths alone and the branch merges cleanly (REQ-15)."""
    ref = al.main_ref(root)
    ok = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ref, "HEAD"], cwd=root, capture_output=True
    )
    if ok.returncode == 0:
        return []
    why = (
        al.main_moved_elsewhere(task, al.load_board(root), ref, root=root)
        if task
        else ["no task given"]
    )
    if not why:
        _log(
            f"agent_done: main ({ref}) moved, but not in this task's paths and the merge is clean; "
            "the merge queue re-runs the gate on the merged result"
        )
        return []
    return [
        f"the branch is not up to date with main ({ref}) and the gate cannot stand: "
        + "; ".join(why)
        + ". Run `scripts/agent_sync`, re-run `make gate`, then agent_done"
    ]


def _handoff_problem(task_id: str, owner: str, root: Path) -> str | None:
    p = root / ".agents" / "handoff" / f"{owner}.md"
    if not p.exists() or f"## {task_id}" not in p.read_text():
        return (
            f".agents/handoff/{owner}.md needs a '## {task_id}' section "
            "(done, next, surprises, open questions) before agent_done"
        )
    return None


def cmd_done(task_id: str, root: Path | None = None, push: bool | None = None) -> None:
    r = root or al.ROOT
    task = al.tasks_by_id(al.load_board(r)).get(task_id)
    if task is None:
        raise AgentError(f"unknown task '{task_id}'")
    _check_role(task["owner"])
    problems = currency_problems(r, task) + gate_record_problems(task_id, r)
    h = _handoff_problem(task_id, task["owner"], r)
    if h:
        problems.append(h)
    if problems:
        raise AgentError("refusing to mark done:\n  - " + "\n  - ".join(problems))
    rec = json.loads((r / "results" / "gates" / f"{task_id}.json").read_text())
    al.write_status(
        task_id,
        r,
        status="done",
        done_at=time.time(),
        gate_sha=rec["sha"],
        owner=task["owner"],
        blocked_reason=None,
    )
    al.git("add", "-A", ".agents/status", "results/gates", ".agents/handoff", root=r)
    al.git("commit", "-q", "-m", f"chore(agents): done {task_id}", root=r, check=False)
    print(f"{task_id}: done (gate {rec['sha'][:10]})")
    branch = al.current_branch(r)
    do_push = (
        al.has_remote(r) and branch != "main" and shutil.which("gh") is not None
        if push is None
        else push
    )
    if do_push:
        _push_and_open_pr(branch, r)
    else:
        _log(f"agent_done: not pushing (branch {branch}); push + open a PR yourself")


def _push_and_open_pr(branch: str, root: Path) -> None:
    """Push the task branch and open a PR for review. Never merges and never enables auto-merge:
    only the integrator's merge queue merges (it re-runs the gate and pushes main)."""
    try:
        al.git("push", "-u", "origin", branch, root=root)
    except RuntimeError as e:
        _log(f"agent_done: push failed: {e}")
        return
    have_pr = (
        subprocess.run(
            ["gh", "pr", "view", branch, "--json", "number"], cwd=root, capture_output=True
        ).returncode
        == 0
    )
    if have_pr:
        return
    r = subprocess.run(
        ["gh", "pr", "create", "--fill", "--base", "main", "--head", branch],
        cwd=root,
        capture_output=True,
        text=True,
    )
    _log(
        r.stdout.strip()
        if r.returncode == 0
        else f"agent_done: gh pr create failed: {r.stderr.strip()}"
    )


# ----------------------------------------------------------------------------- block


def cmd_block(task_id: str, reason: str, root: Path | None = None, push: bool | None = None) -> str:
    """Record a blocked task: preserve WIP on its own branch, then put the blocked status on a
    clean branch off main so it can merge without the half-working code."""
    r = root or al.ROOT
    task = al.tasks_by_id(al.load_board(r)).get(task_id)
    if task is None:
        raise AgentError(f"unknown task '{task_id}'")
    owner = task["owner"]
    _check_role(owner)
    attempts = al.read_status(task_id, r).get("gate_attempts", 0)
    wip_branch = al.current_branch(r)
    if al.dirty_files(r):
        al.git("add", "-A", root=r)
        al.git(
            "commit",
            "-q",
            "--no-verify",
            "-m",
            f"wip({task_id}): blocked, preserved for review",
            root=r,
            check=False,
        )
    has_remote = al.has_remote(r)
    if has_remote and wip_branch != "main" and (push is None or push) and shutil.which("git"):
        al.git("push", "-u", "origin", wip_branch, root=r, check=False)
    ov = al.read_overlay(owner, r)
    blocked = dict(ov.get("blocked", {}))
    blocked[task_id] = reason
    al.write_overlay(owner, r, blocked=blocked, state="working")
    al.fetch_main(r)
    branch = f"agent/{owner}/{task_id}-blocked"
    if al.git("rev-parse", "--verify", "--quiet", branch, root=r, check=False):
        al.git("branch", "-D", branch, root=r, check=False)
    al.git("switch", "-c", branch, al.main_ref(r), root=r)
    al.write_status(
        task_id,
        r,
        status="blocked",
        blocked_reason=reason,
        owner=owner,
        gate_attempts=attempts,
        wip_branch=wip_branch,
    )
    handoff = r / ".agents" / "handoff" / f"{owner}.md"
    handoff.parent.mkdir(parents=True, exist_ok=True)
    with handoff.open("a") as fh:
        fh.write(
            f"\n## {task_id} (BLOCKED)\n- reason: {reason}\n- work in progress is on branch "
            f"`{wip_branch}` (gate attempts: {attempts})\n- next: take the next unblocked task\n"
        )
    al.git("add", "-A", ".agents/status", ".agents/handoff", root=r)
    al.git("commit", "-q", "-m", f"chore(agents): block {task_id}", root=r)
    print(f"{task_id}: blocked ({reason}); WIP preserved on {wip_branch}")
    do_push = has_remote and shutil.which("gh") is not None if push is None else push
    if do_push:
        _push_and_open_pr(branch, r)
    return branch


# ----------------------------------------------------------------------------- board


def cmd_board(root: Path | None = None) -> str:
    r = root or al.ROOT
    board = al.load_board(r)
    rows = []
    for t in board["tasks"]:
        st = al.read_status_on_main(t["id"], r).get("status", "todo")
        local = al.read_status(t["id"], r).get("status", "todo")
        shown = st if local == st else f"{st} (local: {local})"
        rows.append((t["owner"], t.get("launch", ""), t["id"], shown))
    width = max(len(x[2]) for x in rows)
    lines = [
        f"{'owner':9} {'L':3} {'task'.ljust(width)}  status",
        *[f"{o:9} {lnch!s:3} {i.ljust(width)}  {s}" for o, lnch, i, s in rows],
    ]
    return "\n".join(lines)
