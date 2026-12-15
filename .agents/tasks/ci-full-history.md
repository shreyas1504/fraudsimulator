# ci-full-history: GitHub CI: full git history in every job, ownership against the current main, job time limits

## Owner
cursor  (launch 3, priority 28)

## Depends on
- parallel-safe-workflow

## Goal
GitHub CI is red for two reasons that are not the workers' code. lint-test checks out one commit, so check_results reads every pre-registration as edited after its results. The ownership job compares a PR with the base SHA saved when the PR was opened, so a re-run after main is pushed still sees the stale main. Fetch full history everywhere, compare ownership with origin/main fetched at run time, make check_results say plainly when history is shallow, and give every job a time limit so a hang fails within the hour instead of after six.

## Files allowed
Task focus:
- .github/workflows/ci.yml
- scripts/check_results.py
- scripts/board_spec.py
- scripts/build_board.py
- tests/root/test_ci_history.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/ci-full-history`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_ci_history.py`.
1. Every CI job that runs git-history checks (lint-test, doctor-reproduce, ownership, gate) checks out with fetch-depth 0.
2. The ownership job fetches origin/main when it runs and checks the PR against it, not against the PR's saved base SHA.
3. Every CI job has a timeout-minutes limit.
4. In a shallow clone check_results reports that history is shallow (and how to fix it) instead of 'goalposts moved'; in a full clone the real check is unchanged.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=ci-full-history`)
```json
{
  "tests": [
    "tests/root/test_ci_history.py"
  ],
  "min_tests": 6,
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
