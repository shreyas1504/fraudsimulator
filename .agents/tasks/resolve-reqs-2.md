# resolve-reqs-2: Resolve REQ-5: gate coverage measures single-file paths

## Owner
cursor  (launch 1, priority 3)

## Depends on
- agent-ops

## Goal
scripts/run_gate.py turns a coverage path that is a file into its module name before passing it to pytest-cov (directories unchanged), so file-only coverage is really measured.

## Files allowed
Task focus:
- scripts/run_gate.py
- tests/root/test_run_gate_cov.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/resolve-reqs-2`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_run_gate_cov.py`.
1. cov_target maps pkg/mod.py to pkg.mod, a file in a non-package dir to its bare module, and leaves directories and module names alone.
2. An end-to-end pytest-cov run on the mapped target measures the file (no 'never imported' warning) and enforces the floor.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=resolve-reqs-2`)
```json
{
  "tests": [
    "tests/root/test_run_gate_cov.py"
  ],
  "min_tests": 5,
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
