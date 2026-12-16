# resolve-reqs-6: REQ-15 (a gate stands when main moved elsewhere; the queue gates the merge), REQ-A-2, close D-3 and D-7

## Owner
cursor  (launch 3, priority 29)

## Depends on
- ci-full-history

## Goal
Long gates loop forever when main keeps moving. Let agent_done accept a gate when main's newer commits leave the task's paths alone and the branch merges cleanly, and make the merge queue gate the exact merge commit and land it by compare-and-swap. Close D-3 and D-7, align setup_github.sh with 'only the merge queue merges', and give doctor-reproduce room (REQ-A-2).

## Files allowed
Task focus:
- scripts/agentlib.py
- scripts/agentcli.py
- scripts/merge_queue.py
- scripts/setup_github.sh
- scripts/board_spec.py
- scripts/build_board.py
- .github/workflows/ci.yml
- .agents/requests.md
- .agents/DECISIONS_NEEDED.md
- tests/root/test_resolve_reqs_6.py
- tests/root/test_parallel_workflow.py
- tests/root/test_ci_history.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/resolve-reqs-6`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_resolve_reqs_6.py`, `tests/root/test_parallel_workflow.py`, `tests/root/test_agent_ops.py`.
1. agent_done accepts a gate when main moved outside the card's files and the owner's paths and the merge is clean; it refuses, naming the files or the conflict, otherwise.
2. The merge queue re-runs the gate on the prepared merge commit, not the branch tip, and a main change that breaks the branch is rejected.
3. main moves to exactly the gated commit by compare-and-swap; if main moved during the check the branch waits, and no branch is ever merged twice.
4. With --no-rerun the queue applies the agent_done rule to a branch that is behind main.
5. setup_github.sh never enables auto-merge and never requires PRs; main is protected against force-push and deletion.
6. D-3 and D-7 are closed in .agents/DECISIONS_NEEDED.md.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=resolve-reqs-6`)
```json
{
  "tests": [
    "tests/root/test_resolve_reqs_6.py",
    "tests/root/test_parallel_workflow.py",
    "tests/root/test_agent_ops.py"
  ],
  "min_tests": 15,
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
