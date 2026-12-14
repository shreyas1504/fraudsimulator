# readme-numbers: README generator and README-numbers drift test

## Owner
cursor  (launch 1, priority 6)

## Depends on
- agent-ops

## Goal
`scripts/gen_readme.py` renders the headline block from results/**/*.json; CI fails if any README number no longer matches results/. Layered README (30-second, 5-minute, deep-dive).

## Files allowed
Task focus:
- README.md
- scripts/gen_readme.py
- tests/root/readme_numbers/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/readme-numbers`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/readme_numbers`.
1. The README numbers test fails when a results value is changed and passes when regenerated.
2. Missing results render as 'pending', never a made-up number.
3. Every number in README.md and docs/*.md that looks like a result is traceable to a results file.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=readme-numbers`)
```json
{
  "tests": [
    "tests/root/readme_numbers"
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
  ],
  "coverage": {
    "paths": [
      "scripts/gen_readme.py"
    ],
    "min": 80
  }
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
