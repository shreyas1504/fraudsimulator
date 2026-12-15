# parallel-safe-workflow: REQ-13: working in parallel without hiccups (plan section, prompt rules, tooling)

## Owner
cursor  (launch 2, priority 27)

## Depends on
- agent-ops

## Goal
Add the 'Working in parallel without hiccups' section to docs/PLAN.md, the PARALLEL RULES to the three prompts, and the tooling: agent_done currency and gate-SHA check, merge queue pushes main after each merge, merge-aware ownership hook, agent_sync merges main into pushed branches and resolves status-file conflicts, worker-prefixed REQ/D IDs with scripts/agent_next_id, coverage-path validation in build_board, results from a clean commit.

## Files allowed
Task focus:
- docs/PLAN.md
- scripts/agentcli.py
- scripts/agent_done
- scripts/agent_sync
- scripts/agent_next_id
- scripts/merge_queue.py
- scripts/check_ownership.py
- scripts/check_results.py
- scripts/run_gate.py
- scripts/build_board.py
- scripts/board_spec.py
- scripts/sync_remote.sh
- .agents/PROMPT_*.md
- .agents/requests.md
- .agents/DECISIONS_NEEDED.md
- tests/root/test_parallel_workflow.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/parallel-safe-workflow`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_parallel_workflow.py`, `tests/root/test_agent_ops.py`.
1. agent_done refuses a branch that is behind main or whose gate predates the sync, and never enables auto-merge.
2. The merge queue pushes main after each merge (never forced); --no-push and a failed push leave the local merge in place.
3. In a merge commit the ownership hook checks only files that differ from MERGE_HEAD, and still catches a worker edit inside the merge.
4. agent_sync rebases an unpushed branch, merges main into a pushed one without rewriting it, resolves status-file-only conflicts to the branch copy, and stops on real conflicts.
5. scripts/agent_next_id prints the next worker-prefixed ID from main and the local copy; the templates ask for prefixed IDs.
6. build_board refuses coverage paths outside the task's files or written as module names; the real board passes.
7. The gate checks committed results with check_results --require-clean before reproducing them.
8. docs/PLAN.md has the section right after the worker loop; every prompt carries the PARALLEL RULES verbatim.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=parallel-safe-workflow`)
```json
{
  "tests": [
    "tests/root/test_parallel_workflow.py",
    "tests/root/test_agent_ops.py"
  ],
  "min_tests": 30,
  "lint": [
    "scripts",
    "contracts",
    "app",
    "api",
    "tests/root"
  ],
  "regression": [
    "tests/root"
  ]
}
```

## Definition of done
- Acceptance tests were written first, are listed in this card, and all pass.
- `make gate TASK=<id>` is green on the final commit (ruff, task tests, regression, >= 80% coverage on the task's modules).
- Runs end to end through its public entry point (`make` target, Dagster asset, API route or app page), not only a notebook.
- Deterministic: two runs with the same seed give identical results hashes.
- Every number written anywhere comes from a results JSON with provenance (see contracts/results.py).
- ADR draft and lab-notebook entry saved under .agents/handoff/drafts/<worker>/ (the integrator finalizes them into docs/).
- PR is open from agent/<worker>/<task>, `scripts/agent_done <id>` succeeded, and a `## <id>` handoff section exists.
