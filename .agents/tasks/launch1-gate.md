# launch1-gate: LAUNCH 1 gate: tag v1.0

## Owner
cursor  (launch 1, priority 18)

## Depends on
- x1-agent-sim
- x2-firewall
- x3-eval
- m1-leaky-vs-honest
- x4-arena
- x4-bench-release
- readme-numbers
- adrs-launch1

## Goal
Go/no-go: all tests green, `make reproduce` works on a fresh clone (no keys), README numbers test green, `make doctor` green, ADRs and prereg results filled (hit or miss). Then tag v1.0 and write the release notes.

## Files allowed
Task focus:
- docs/launch/launch1.md
- CHANGELOG.md

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/launch1-gate`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/launch1`.
1. scripts/launch_gate.py passes on a fresh clone in a temp dir with an empty environment.
2. Every prereg file has a Result section linking its results JSON.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=launch1-gate`)
```json
{
  "tests": [
    "tests/root/launch1"
  ],
  "min_tests": 3,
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
