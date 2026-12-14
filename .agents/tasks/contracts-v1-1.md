# contracts-v1-1: Contracts 1.1.0: attack variant id in ground_truth

## Owner
cursor  (launch 1, priority 1)

## Depends on
- agent-ops

## Goal
Additive contract change required by the X3 pre-registration (held-out attack variants): optional integer `ground_truth.variant` in 1..5. Bumps CONTRACT_VERSION to 1.1.0 and the schema lock.

## Files allowed
Task focus:
- contracts/**
- tests/root/test_contracts.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/contracts-v1-1`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_contracts.py`.
1. ground_truth.variant accepts integers 1..5 and rejects 0, 6 and non-integers; events without it still validate.
2. CONTRACT_VERSION and schemas.lock.json agree (1.1.0).

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=contracts-v1-1`)
```json
{
  "tests": [
    "tests/root/test_contracts.py"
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
