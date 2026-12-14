# m0-foundation: M0 foundation: pyproject extras, Makefile, ruff, pytest, pre-commit, CI, data script, doctor

## Owner
cursor  (launch 0, priority 0)

## Depends on
- p0-product-brief

## Goal
`make test`, `make lint`, `make doctor`, CI and dataset checksum verification all work on an empty package.

## Files allowed
Task focus:
- (see goal)

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/m0-foundation`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_m0_foundation.py`.
1. tests/root/test_m0_foundation.py

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=m0-foundation`)
```json
{
  "tests": [
    "tests/root/test_m0_foundation.py"
  ],
  "min_tests": 30,
  "lint": [
    "scripts",
    "contracts",
    "app",
    "api",
    "tests/root"
  ],
  "commands": [
    [
      "{python}",
      "scripts/build_board.py",
      "--check"
    ]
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
