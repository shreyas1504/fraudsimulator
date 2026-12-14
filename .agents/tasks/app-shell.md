# app-shell: App shell: Home.py, navigation, results loader, honesty banner

## Owner
cursor  (launch 1, priority 6)

## Depends on
- agent-ops

## Goal
Streamlit multipage shell that reads results/*.json (never hard-coded numbers), shows the 'all data is simulated' banner on every page, and runs without any upload.

## Files allowed
Task focus:
- app/Home.py
- app/shell/**
- tests/root/app_shell/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/app-shell`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/app_shell`.
1. streamlit.testing.AppTest smoke test for Home and for every page that exists.
2. Every number rendered comes from a results file (test greps for numeric literals).
3. The banner is on every page.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=app-shell`)
```json
{
  "tests": [
    "tests/root/app_shell"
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
      "app/shell"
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
