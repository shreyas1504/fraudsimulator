#!/usr/bin/env python3
"""`make gate TASK=<id>`: run the task's gate and write results/gates/<id>.json.

The gate spec lives in .agents/board.json under tasks[].gate:
  tests          [paths]  task tests; each path must exist and the run must collect >= min_tests
  min_tests      int      refuse a gate that collects fewer tests (tests-first rule)
  coverage       {paths: [...], min: 80}   coverage floor on the task's own modules
  regression     [paths]  owner's whole test dir(s): earlier tasks must keep passing
  lint           [paths]  ruff check + ruff format --check
  results        [files]  must exist, validate against the results envelope, prereg predates run
  reproduce      cmd      run twice; the results hash must be identical (determinism)
  commands       [argv]   extra checks
Plus always: clean tree (so the evidence matches a commit) and the ownership check.

Failing three times, or exceeding 90 minutes, marks the task blocked (exit code 3).
Tasks named `<id>-blocked` are status-only branches: only the ownership check runs.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agentlib as al


def run(
    name: str, argv: list[str], root: Path, env: dict[str, str] | None = None
) -> dict[str, Any]:
    t0 = time.time()
    p = subprocess.run(
        argv, cwd=root, capture_output=True, text=True, env={**os.environ, **(env or {})}
    )
    out = (p.stdout + p.stderr).strip()
    print(f"[gate] {'ok  ' if p.returncode == 0 else 'FAIL'} {name} ({time.time() - t0:.1f}s)")
    if p.returncode != 0:
        print("\n".join(out.splitlines()[-25:]))
    return {
        "name": name,
        "argv": argv,
        "returncode": p.returncode,
        "seconds": round(time.time() - t0, 2),
        "tail": out.splitlines()[-15:],
    }


def cov_target(root: Path, path: str) -> str:
    """pytest-cov treats a `--cov` value that is not a directory as an importable module name, so a
    file path measures nothing. Turn `pkg/mod.py` into `pkg.mod` when every parent is a package;
    for a file in a non-package directory use the bare module name. Directories pass through."""
    if not (path.endswith(".py") and (root / path).is_file()):
        return path
    rel = Path(path).with_suffix("")
    cur = root
    for part in rel.parts[:-1]:
        cur = cur / part
        if not (cur / "__init__.py").exists():
            return rel.name
    return ".".join(rel.parts)


def cov_args(root: Path, paths: list[str], workdir: Path) -> list[str]:
    """pytest-cov flags for a card's coverage paths.

    Directories pass straight through. A single file must not become `--cov=pkg.mod`: pytest-cov
    then imports the module before the tests (with NumPy 2 that breaks every later NumPy import:
    "cannot load module more than once per process", REQ-10). Nor can it stay `--cov=pkg/mod.py`,
    which measures nothing ("No data to report") and passes silently. So a card with files gets a
    coverage config that measures the parent directories by path and reports only the listed files
    and directories. A file that is never imported then counts as 0%, not as no data."""
    files = [p for p in paths if p.endswith(".py") and (root / p).is_file()]
    if not files:
        return [f"--cov={cov_target(root, p)}" for p in paths]
    sources, include = [], []
    for p in paths:
        if p in files:
            parent = Path(p).parent.as_posix()
            sources.append(parent if parent != "." else ".")
            include.append(p)
        elif (root / p).is_dir():
            sources.append(p)
            include.append(f"{p.rstrip('/')}/*")
        else:  # a module name: keep the old behaviour for it
            sources.append(p)
    sources = list(dict.fromkeys(sources))
    workdir.mkdir(parents=True, exist_ok=True)
    rc = workdir / "gate-coverage.rc"
    rc.write_text(
        "[run]\nbranch = True\nsource =\n"
        + "".join(f"    {s}\n" for s in sources)
        + "[report]\ninclude =\n"
        + "".join(f"    {i}\n" for i in include)
    )
    return [*(f"--cov={s}" for s in sources), f"--cov-config={rc}"]


def collect_count(paths: list[str], root: Path) -> tuple[int, dict[str, Any]]:
    step = run("collect", [sys.executable, "-m", "pytest", "--collect-only", "-q", *paths], root)
    text = "\n".join(step["tail"])
    m = re.search(r"(\d+) tests? collected", text) or re.search(r"^(\d+) tests? ", text, re.M)
    n = int(m.group(1)) if m else len([ln for ln in text.splitlines() if "::" in ln])
    return n, step


def build_and_run(
    task_id: str, spec: dict[str, Any], root: Path, branch: str, base: str
) -> list[dict]:
    py = sys.executable
    steps: list[dict] = []

    def add(name: str, argv: list[str], env: dict[str, str] | None = None) -> bool:
        s = run(name, argv, root, env)
        steps.append(s)
        return s["returncode"] == 0

    bad = al.non_bookkeeping(al.dirty_files(root))
    if bad:
        steps.append(
            {
                "name": "clean-tree",
                "argv": [],
                "returncode": 1,
                "seconds": 0,
                "tail": [f"commit your work first; uncommitted: {bad[:8]}"],
            }
        )
        print(f"[gate] FAIL clean-tree: uncommitted files {bad[:8]}")
        return steps
    own = ["--base", base, "--branch", branch]
    add("ownership", [py, "scripts/check_ownership.py", *own])
    tests = spec.get("tests", [])
    missing = [t for t in tests if not (root / t).exists()]
    if missing:
        steps.append(
            {
                "name": "tests-exist",
                "argv": [],
                "returncode": 1,
                "seconds": 0,
                "tail": [f"write the task's tests first; missing: {missing}"],
            }
        )
        print(f"[gate] FAIL tests-exist: write the task's tests first; missing {missing}")
        return steps
    if tests:
        n, step = collect_count(tests, root)
        need = int(spec.get("min_tests", 1))
        ok = step["returncode"] == 0 and n >= need
        steps.append(
            {
                "name": "min-tests",
                "argv": [],
                "returncode": 0 if ok else 1,
                "seconds": 0,
                "tail": [f"collected {n}, need >= {need}"],
            }
        )
        print(f"[gate] {'ok  ' if ok else 'FAIL'} min-tests (collected {n}, need >= {need})")
        cmd = [py, "-m", "pytest", "-q", *tests]
        cov = spec.get("coverage")
        if cov:
            workdir = Path(tempfile.mkdtemp(prefix="gate-cov-"))
            cmd += cov_args(root, cov["paths"], workdir)
            cmd += [
                "--cov-report=term-missing:skip-covered",
                f"--cov-fail-under={cov.get('min', 80)}",
            ]
        add("task-tests", cmd)
    if spec.get("regression"):
        add("regression", [py, "-m", "pytest", "-q", *spec["regression"]])
    lint = [p for p in spec.get("lint", []) if (root / p).exists()]
    if lint:
        add("ruff-check", [py, "-m", "ruff", "check", "--no-cache", *lint])
        add("ruff-format", [py, "-m", "ruff", "format", "--check", "--no-cache", *lint])
    for argv in spec.get("commands", []):
        add(" ".join(argv[:3]), [py if a == "{python}" else a for a in argv])
    if spec.get("results"):
        # the committed files, before reproduce overwrites them: results come from a clean commit
        add(
            "results-clean-commit",
            [py, "scripts/check_results.py", "--require-clean", *spec["results"]],
        )
    if spec.get("reproduce"):
        cmd = spec["reproduce"].replace("{python}", py)
        files = spec.get("results", [])
        if add("reproduce-1", ["bash", "-c", cmd]):
            h1 = [
                subprocess.run(
                    [py, "scripts/check_results.py", "--hash", f],
                    cwd=root,
                    capture_output=True,
                    text=True,
                ).stdout.strip()
                for f in files
            ]
            if add("reproduce-2", ["bash", "-c", cmd]):
                h2 = [
                    subprocess.run(
                        [py, "scripts/check_results.py", "--hash", f],
                        cwd=root,
                        capture_output=True,
                        text=True,
                    ).stdout.strip()
                    for f in files
                ]
                same = bool(h1) and h1 == h2 and all(h1)
                steps.append(
                    {
                        "name": "determinism",
                        "argv": [],
                        "returncode": 0 if same else 1,
                        "seconds": 0,
                        "tail": [f"run1={h1}", f"run2={h2}"],
                    }
                )
                print(f"[gate] {'ok  ' if same else 'FAIL'} determinism (same seed, same hash)")
    if spec.get("results"):
        add("results-envelope", [py, "scripts/check_results.py", *spec["results"]])
    return steps


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: run_gate.py <task-id>", file=sys.stderr)
        return 2
    task_id = args[0]
    root = al.ROOT
    board = al.load_board(root)
    status_only = task_id.endswith("-blocked")
    base_id = task_id[: -len("-blocked")] if status_only else task_id
    task = al.tasks_by_id(board).get(base_id)
    if task is None:
        print(f"unknown task '{task_id}'", file=sys.stderr)
        return 2
    st = al.read_status(base_id, root)
    if st.get("status") == "blocked" and not status_only:
        print(
            f"{task_id} is blocked: {st.get('blocked_reason')}. Take the next task.",
            file=sys.stderr,
        )
        return 3
    branch = os.environ.get("GITHUB_HEAD_REF") or al.current_branch(root)
    base = os.environ.get("AGENT_GATE_BASE") or al.main_ref(root)
    t0 = time.time()
    spec = {} if status_only else dict(task.get("gate", {}))
    steps = build_and_run(task_id, spec, root, branch, base)
    passed = all(s["returncode"] == 0 for s in steps) and bool(steps)
    # A dirty tree is a usage error, not a failed attempt; it does not count toward the 3.
    only_dirty = not passed and all(
        s["returncode"] == 0 or s["name"] == "clean-tree" for s in steps
    )
    attempts = int(st.get("gate_attempts", 0)) + (0 if passed or only_dirty else 1)
    record = {
        "schema": 1,
        "task": task_id,
        "passed": passed,
        "sha": al.head_sha(root),
        "branch": branch,
        "finished_at": time.time(),
        "duration_seconds": round(time.time() - t0, 1),
        "attempt": attempts if not passed else int(st.get("gate_attempts", 0)) + 1,
        "python": sys.version.split()[0],
        "steps": steps,
    }
    out = root / "results" / "gates" / f"{task_id}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2) + "\n")
    print(
        f"[gate] {task_id}: {'PASS' if passed else 'FAIL'} @ {record['sha'][:10]} -> {out.relative_to(root)}"
    )
    if passed or status_only:
        return 0
    claimed_at = st.get("claimed_at")
    too_long = bool(claimed_at) and (time.time() - float(claimed_at)) / 60 > al.MAX_TASK_MINUTES
    fields: dict[str, Any] = {"gate_attempts": attempts}
    if st.get("status", "todo") == "todo":
        fields["status"] = "claimed"
    if attempts >= al.MAX_GATE_ATTEMPTS or too_long:
        why = (
            f"{attempts} failed gate attempts"
            if attempts >= al.MAX_GATE_ATTEMPTS
            else f"exceeded {al.MAX_TASK_MINUTES} minutes"
        )
        al.write_status(base_id, root, **fields)
        print(
            f'[gate] BLOCKED: {why}. Run: scripts/agent_block {task_id} "{why}: <what you tried>"'
        )
        return 3
    al.write_status(base_id, root, **fields)
    print(
        f"[gate] attempt {attempts}/{al.MAX_GATE_ATTEMPTS}; fix and re-run `make gate TASK={task_id}`"
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
