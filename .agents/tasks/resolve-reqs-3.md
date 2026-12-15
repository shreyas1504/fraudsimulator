# resolve-reqs-3: Resolve REQ-6, REQ-7, REQ-8: portable fixture hash task, task-scoped coverage, agent_sync leaves done branches alone

## Owner
cursor  (launch 2, priority 24)

## Depends on
- agent-ops

## Goal
REQ-7 (m2b-metrics and m2b-chaos measure coverage of their own modules only), REQ-8 (scripts/agent_sync does not rebase a branch whose task is done), REQ-6 (new claude-a task x2b-portable-fixture-hash).

## Files allowed
Task focus:
- scripts/agent_sync
- scripts/board_spec.py
- tests/root/test_agent_ops.py
- tests/root/test_resolve_reqs_3.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/resolve-reqs-3`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_resolve_reqs_3.py`, `tests/root/test_agent_ops.py`.
1. The m2b-metrics gate measures coverage of pipeline/bench.py and the m2b-chaos gate of streaming/chaos.py; the 80% floor is unchanged.
2. agent_sync on a branch whose task is done leaves HEAD where the gate record pins it and the merge queue still merges it; a claimed branch is still rebased.
3. The board has the new claude-a task x2b-portable-fixture-hash with a card.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=resolve-reqs-3`)
```json
{
  "tests": [
    "tests/root/test_resolve_reqs_3.py",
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
