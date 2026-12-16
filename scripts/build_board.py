#!/usr/bin/env python3
"""Render .agents/board.json, .agents/tasks/*.md and .agents/PROMPT_*.md from scripts/board_spec.py.

Run after editing board_spec.py:  python scripts/build_board.py
`--check` exits 1 if the committed files are stale (used by tests and CI).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from textwrap import dedent

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agentlib as al  # noqa: E402
import board_spec as spec  # noqa: E402
import yaml  # noqa: E402

HEADLINE_FILES = {
    h["file"]
    for h in yaml.safe_load((ROOT / "docs" / "readme_headlines.yaml").read_text())["headlines"]
}

AREA = {"claude-a": "agentguard", "claude-b": "fraudlab"}
LINT = {
    "claude-a": ["agentguard", "tests/agentguard", "experiments"],
    "claude-b": ["fraudlab", "tests/fraudlab", "experiments", "streaming", "pipeline"],
    "cursor": ["scripts", "contracts", "app", "api", "tests/root"],
}


def slug(task_id: str) -> str:
    return task_id.replace("-", "_")


def _expand_braces(pattern: str) -> list[str]:
    m = re.search(r"\{([^{}]*)\}", pattern)
    if not m:
        return [pattern]
    return [
        x
        for alt in m.group(1).split(",")
        for x in _expand_braces(pattern[: m.start()] + alt + pattern[m.end() :])
    ]


def coverage_problems(t: dict) -> list[str]:
    """A gate's coverage paths must name the task's own modules (REQ-7: a card measured all of
    `pipeline/` with one task's tests). A file must be one of the task's files; a directory must
    contain one of them. Paths only: module names are imported early by pytest-cov (REQ-10)."""
    pats = [x for f in t.get("files", []) for x in _expand_braces(f.split(" ")[0])]
    problems = []
    for c in t.get("cov") or []:
        path = c.rstrip("/")
        is_file = path.endswith(".py")
        if not is_file and ("." in path or ("/" not in path and not (ROOT / path).is_dir())):
            problems.append(
                f"{t['id']}: coverage path '{c}' looks like a module name; use a file or directory path"
            )
            continue
        if is_file:
            ok = al.matches(path, pats)
        else:
            ok = any(p.startswith(path + "/") for p in pats) or al.matches(path + "/x.py", pats)
        if not ok:
            problems.append(
                f"{t['id']}: coverage path '{c}' is not one of the task's own files {pats}"
            )
    return problems


def compile_tasks() -> list[dict]:
    tasks: list[dict] = []
    by_id = {t["id"]: t for t in spec.T}
    # generated pre-registration tasks
    prereg_ids = [t["id"] for t in spec.T if t["prereg"]]
    order = [i for i in spec.PREREG_ORDER if i in prereg_ids] + [
        i for i in prereg_ids if i not in spec.PREREG_ORDER
    ]
    assert set(order) == set(prereg_ids), "PREREG_ORDER must list every prereg task"
    cov_problems = [p for t in spec.T for p in coverage_problems(t)]
    if cov_problems:
        raise SystemExit("build_board: bad coverage paths:\n  " + "\n  ".join(cov_problems))
    cursor_order = (
        ["contracts-v1-1", "resolve-reqs-1", "resolve-reqs-2"]
        + [f"prereg-{i}" for i in order[:3]]
        + ["app-shell", "readme-numbers"]
        + [f"prereg-{i}" for i in order[3:]]
        + [
            "x4-arena",
            "x4-bench-release",
            "adrs-launch1",
            "launch1-gate",
            "resolve-reqs-3",
            "resolve-reqs-4",
            "resolve-reqs-5",
            "parallel-safe-workflow",
            "ci-full-history",
            "resolve-reqs-6",
            "m7-serving",
            "m7-app",
            "launch2-gate",
            "launch3-gate",
            "launch4-gate",
        ]
    )
    for t in spec.T:
        owner = t["owner"]
        item = {
            "id": t["id"],
            "title": t["title"],
            "owner": owner,
            "launch": t["launch"],
            "depends_on": list(t["depends_on"]) + ([f"prereg-{t['id']}"] if t["prereg"] else []),
            "prereg_required": bool(t["prereg"]),
            "prereg_file": f"docs/preregistration/{t['id']}.md" if t["prereg"] else None,
            "goal": t["goal"],
            "files": t["files"],
            "acceptance": t["acceptance"],
            "adr": t["adr"],
            "extra_done": t["extra_done"],
            "results": t["results"],
        }
        if t.get("boot"):
            item["priority"] = 0
            item["gate"] = {
                "tests": t["gate_tests"],
                "min_tests": t["min_tests"],
                "lint": LINT["cursor"],
                "commands": [["{python}", "scripts/build_board.py", "--check"]],
            }
        elif owner == "cursor":
            item["priority"] = cursor_order.index(t["id"]) + 1
            gate = {
                "tests": t["gate_tests"],
                "min_tests": t["min_tests"],
                "lint": LINT["cursor"],
                "regression": ["tests/root"],
            }
            if t.get("cov"):
                gate["coverage"] = {"paths": t["cov"], "min": 80}
            if t["results"]:
                gate["results"] = t["results"]
            if t.get("reproduce"):
                gate["reproduce"] = t["reproduce"]
            item["gate"] = gate
        else:
            area = AREA[owner]
            item["priority"] = [x["id"] for x in spec.T if x["owner"] == owner].index(t["id"]) + 1
            gate = {
                "tests": [f"tests/{area}/{slug(t['id'])}"],
                "min_tests": t["min_tests"],
                "regression": [f"tests/{area}"],
                "lint": LINT[owner],
            }
            if t.get("cov"):
                gate["coverage"] = {"paths": t["cov"], "min": 80}
            if t["results"]:
                gate["results"] = t["results"]
            if t.get("reproduce"):
                gate["reproduce"] = t["reproduce"]
            headline_files = [r for r in t["results"] if r in HEADLINE_FILES]
            if headline_files:  # the metric-name contract in docs/readme_headlines.yaml
                gate["commands"] = [
                    ["{python}", "scripts/gen_readme.py", "--require", *headline_files]
                ]
            item["gate"] = gate
        tasks.append(item)
    for tid in order:
        t = by_id[tid]
        tasks.append(
            {
                "id": f"prereg-{tid}",
                "title": f"Pre-register {tid}",
                "owner": "cursor",
                "launch": t["launch"],
                "depends_on": ["agent-ops"],
                "prereg_required": False,
                "prereg_file": None,
                "goal": (
                    f"Write docs/preregistration/{tid}.md (hypothesis, metrics, success threshold, data and split, method, "
                    f"baselines, what counts as a miss, limitations, result placeholder) BEFORE {t['owner']} runs the experiment. "
                    "The person setting the goalposts is not the one measuring them."
                ),
                "files": [f"docs/preregistration/{tid}.md"],
                "acceptance": [
                    f"`python scripts/check_prereg.py docs/preregistration/{tid}.md` passes (all sections, numeric threshold).",
                    "Thresholds cite the PRD north star or a stated prior; none are chosen after seeing results.",
                ],
                "adr": [],
                "extra_done": [],
                "results": [],
                "priority": cursor_order.index(f"prereg-{tid}") + 1,
                "gate": {
                    "commands": [
                        ["{python}", "scripts/check_prereg.py", f"docs/preregistration/{tid}.md"]
                    ]
                },
            }
        )
    return tasks


def render_card(t: dict) -> str:
    owner = t["owner"]
    own_globs = spec.OWNERSHIP[owner] if owner != "cursor" else spec.CURSOR_SURFACE
    gate = t["gate"]
    lines = [
        f"# {t['id']}: {t['title']}",
        "",
        "## Owner",
        f"{owner}  (launch {t['launch']}, priority {t['priority']})",
        "",
        "## Depends on",
        *(["- " + d for d in t["depends_on"]] or ["- (nothing beyond agent-ops)"]),
        "",
        "## Goal",
        t["goal"],
        "",
        "## Files allowed",
        "Task focus:",
        *(["- " + f for f in t["files"]] or ["- (see goal)"]),
        "",
        "Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch "
        f"`agent/{owner}/{t['id']}`):",
        *("- `" + g + "`" if owner != "cursor" else "- " + g for g in own_globs),
        "- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/"
        + owner
        + ".md`, `.agents/handoff/drafts/"
        + owner
        + "/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`",
        "",
        "## Acceptance tests",
        "Write these FIRST (failing), then build. Tests live in "
        + (", ".join(f"`{p}`" for p in gate.get("tests", [])) or "(none: file check only)")
        + ".",
        *(f"{i}. {a}" for i, a in enumerate(t["acceptance"], 1)),
        "",
        "## Pre-registration",
        (
            f"REQUIRED: `{t['prereg_file']}` (written by cursor in task `prereg-{t['id']}`). Do not run the experiment until that task is done on main; "
            "the file must not change after your results exist. Fill its `## Result` section only via the integrator's review."
            if t["prereg_required"]
            else "Not required."
        ),
        "",
        "## ADRs (drafts go to `.agents/handoff/drafts/" + owner + "/`)",
        *(["- " + a for a in t["adr"]] or ["- none for this task"]),
        "",
        "## Results files" if t["results"] else "## Results files (none)",
        *(
            [
                "- `"
                + r
                + "` (contracts results envelope, with provenance; produced by `"
                + str(gate.get("reproduce", "the experiment's reproduce command")).replace(
                    "{python}", "python"
                )
                + "`)"
                for r in t["results"]
            ]
        ),
        "",
        "## Gate (`make gate TASK=" + t["id"] + "`)",
        "```json",
        json.dumps(gate, indent=2),
        "```",
        "",
        "## Definition of done",
        *("- " + d for d in spec.COMMON_DONE),
        *("- " + d for d in t["extra_done"]),
        "",
    ]
    return "\n".join(lines)


PROMPT_TEMPLATE = dedent(
    """\
    ROLE = {role}

    You are one of three AI workers building AgentGuard, an open-source firewall and
    benchmark for AI-agent payments. The main checkout is the parent of `git rev-parse --git-common-dir`; you work in your own worktree (see SETUP).
    Work autonomously, back to back, until nothing is left for you. Do not ask me
    questions; log them in .agents/DECISIONS_NEEDED.md and keep going.

    SOURCES OF TRUTH (read them first, every run, in this order)
    1. docs/PLAN.md  (full build plan) and docs/PRD.md (north star and anti-goals)
    2. .agents/board.json, then your task cards in .agents/tasks/
    3. .agents/handoff/{role}.md  (your own notes from the last run)

    WHO DOES WHAT
    - cursor  = Integrator. Writes every pre-registration BEFORE its owner runs the experiment;
      owns root files, contracts/, docs/, scripts/, .agents tooling, app/Home.py + shell, site/,
      README, CI; builds X4 (Agent Checkout Arena); reviews merged work; runs launch gates.
    - claude-a = Product engine. X1 agent simulator, X2 firewall + SDK, X3 evaluation and attacker,
      X5 adapters, X6 upgrades. Owns: agentguard/**, tests/agentguard/**, experiments/x*,
      configs/agentguard/**, results/agentguard/**, mk/product.mk, app/pages/agent_*.
    - claude-b = Lab and data. M1, M2, M2b, M3, M4, M5, M6. Owns: fraudlab/**, streaming/**,
      pipeline/**, dbt/**, tests/fraudlab/**, experiments/m*, configs/lab/**, results/lab/**,
      mk/lab.mk, docker-compose.lab.yml, app/pages/lab_*.
    Never edit files outside your ownership (the pre-commit hook and CI enforce it). Need a
    dependency, a contract change or a gate change? Append it to .agents/requests.md and move on.

    SETUP (once per worktree)
    - You work in your own git worktree ({worktree}). Run: `export AGENT_ROLE={role}` and `{setup}`.
    - One branch per task: agent/{role}/<task-id> (created by scripts/agent_claim from main).
    - Contracts in contracts/ are the only shared code. Code against them; never import another track's package.

    THE LOOP (repeat until idle)
    1. `scripts/agent_sync` (brings your task branch up to date with main: rebase if never pushed, merge main in if pushed;
       main is origin/main or the local merge-queue main) and re-read the sources of truth.
    2. `scripts/agent_next {role} --wait 600`. If it prints `idle` or `stop`: write your summary and stop.
       (It waits only for your own PRs to merge; other workers' dependencies are never awaited.)
    3. `scripts/agent_claim <task-id>`. Read the task card completely, and its pre-registration if the card has one.
    4. Write the failing acceptance tests first (tests/<area>/<task_id_with_underscores>/), then build.
    5. `scripts/agent_sync`, then run `make gate TASK=<task-id>` until it passes. If the gate prints BLOCKED (3 failed attempts or 90 minutes):
       run `scripts/agent_block <task-id> "<reason and what you tried>"` and take the next task.
    6. Save the ADR draft, lab-notebook entry and any figures per the card; commit in small steps
       (conventional commits; the pre-commit hooks must pass: never use --no-verify).
    7. Append a `## <task-id>` section to .agents/handoff/{role}.md (done, next, surprises, open
       questions), commit it, run `scripts/agent_sync` again and re-run the gate if main moved, then run
       `scripts/agent_done <task-id>`. It refuses unless the branch is up to date with main and the gate passed on
       that exact commit. It pushes the branch and opens a PR for review when GitHub is reachable, never enables
       auto-merge: only the integrator's merge queue (scripts/merge_queue.py) merges, after re-running the gate in a
       clean worktree, and it pushes main after each merge. `agent_next --wait` waits for the merge.
    8. Go straight back to step 1. Do not wait for me.

    HARD RULES
    - One task at a time. Build, test, gate, then move on. Never start the next task early.
    - Never skip, delete or weaken a test or gate to get green. A gate change goes through .agents/requests.md to cursor.
    - Every number in any doc must come from a results/*.json file with provenance (git SHA, config hash,
      data hash, seed): use contracts.results.build_envelope. No hand-typed results.
    - $0 infrastructure: no paid service, no API key needed to run or reproduce (`make doctor` must pass).
      LLM features are optional plug-ins with cached outputs. No non-free dependency or docker image.
    - No secrets, no force push, no deleting other workers' branches, no real payment or customer data.
      Simulated data only; the attack generator only emits simulated sessions against simulated merchants.
    - Experiments need a merged pre-registration in docs/preregistration/. If it is missing, take another task.
      Never edit a pre-registration. Report misses honestly in your results and handoff.
    - Questions only the human can answer go in .agents/DECISIONS_NEEDED.md; keep working on other tasks.
    - If .agents/STOP exists (here or in the main checkout; agent_next prints `stop`), finish and commit your
      current step, then exit.
    - Per task limits: 3 gate attempts, about 90 minutes. Exceed either: agent_block, then move on.

    PARALLEL RULES (three workers share one main; docs/PLAN.md, "Working in parallel without hiccups")
    - Before the gate and again before agent_done, bring your branch up to date with main (rebase if never pushed, merge main in if pushed; never force-push), then re-run the gate on that exact commit.
      `scripts/agent_sync` picks rebase or merge for you; agent_done refuses a branch that is behind main.
    - Produce results only from a clean commit.
      Commit the code first, then run the experiment (provenance `git_dirty: false`; the gate refuses results from a dirty tree).
    - In shared files, one entry per line.
      Makefile registries, mk/*.mk, requests and decisions: never extend a wrapped shared line.
    - Check main before taking a REQ/D number.
      `scripts/agent_next_id REQ {role}` (or `D`) prints the next free worker-prefixed ID (REQ-A-n, REQ-B-n, REQ-C-n).
    - Any number that depends on clock time is volatile and must stay out of the results hash, with a test proving it.
      Latencies, throughputs and counts inside a time window: flag them volatile; the test changes them and the hash must not move.
    - Only the merge queue merges.
      Never merge a PR yourself and never enable auto-merge; the queue re-runs your gate and pushes main.
    - Don't trust GitHub checks until main is pushed.
      While GitHub's main lags the local main, the local merge queue's verdict is the check.

    WHEN YOU STOP, print: tasks done, tasks blocked (with reason), decisions needed, and the next task you would take.

    IF I SAY "continue": re-run THE LOOP from step 1.
    """
)

CURSOR_EXTRA = dedent(
    """\

    INTEGRATOR DUTIES (cursor only)
    - Each run: write the pre-registrations the workers need next (check .agents/board.json and
      `scripts/agent_board`), apply cross-owner requests from .agents/requests.md, review merged work against
      task cards, finalize ADRs from .agents/handoff/drafts/, build X4 and the app shell once the X2 and X3
      gates are done, README, site, CI, release tags, launch gates.
    - You own: root files, contracts/, docs/, app/Home.py and shell, site/, scripts/, .agents tooling.
    """
)


def render_prompt(role: str) -> str:
    worktree = {
        "cursor": "the main checkout",
        "claude-a": "../agentguard-claude-a",
        "claude-b": "../agentguard-claude-b",
    }[role]
    text = PROMPT_TEMPLATE.format(
        role=role, repo=str(ROOT), worktree=worktree, setup=spec.WORKER_SETUP[role]
    )
    return text + (CURSOR_EXTRA if role == "cursor" else "")


def outputs() -> dict[Path, str]:
    tasks = compile_tasks()
    board = {
        "version": 1,
        "description": "Static task graph. Dynamic status lives in .agents/status/<task>.json (one file per task, no merge conflicts); `scripts/agent_board` shows both.",
        "ownership": spec.OWNERSHIP,
        "tasks": tasks,
    }
    out: dict[Path, str] = {ROOT / ".agents" / "board.json": json.dumps(board, indent=2) + "\n"}
    for t in tasks:
        out[ROOT / ".agents" / "tasks" / f"{t['id']}.md"] = render_card(t)
    for role in spec.WORKER_SETUP:
        out[ROOT / ".agents" / f"PROMPT_{role}.md"] = render_prompt(role)
    return out


def main(argv: list[str]) -> int:
    outs = outputs()
    if "--check" in argv:
        stale = [
            str(p.relative_to(ROOT))
            for p, text in outs.items()
            if not p.exists() or p.read_text() != text
        ]
        for s in stale:
            print(f"build_board: stale {s} (run python scripts/build_board.py)", file=sys.stderr)
        return 1 if stale else 0
    for p, text in outs.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    print(f"build_board: wrote {len(outs)} files ({len(compile_tasks())} tasks)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
