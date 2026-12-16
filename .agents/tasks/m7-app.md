# m7-app: M7 remaining app pages (lab_* and agent_* assembly), deploy docs

## Owner
cursor  (launch 4, priority 31)

## Depends on
- app-shell
- m3-leaderboard
- m4-decision
- m5-queue

## Goal
Assemble Results overview, Leaky vs Honest, Leaderboard, Decision Lab, Queue Simulator pages (page code from claude-b under app/pages/lab_*; integrate and smoke-test), Streamlit Community Cloud and Hugging Face Space deploy docs.

## Files allowed
Task focus:
- app/**
- app/pages/lab_*.py (integrator override of the B glob: no claude-b task builds them)
- docs/deploy.md
- .agents/DECISIONS_NEEDED.md

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/m7-app`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/m7_app`.
1. AppTest smoke test for every page, with the committed results and with an empty results folder.
2. Each lab page shows its numbers straight from results/lab/*.json (a changed file changes the page) with provenance; no hard-coded numbers.
3. The Decision Lab recomputes the cheapest action from the M4 cost functions when the costs change.
4. The deployed URL loads without an upload: no page asks for a file, deploy files for Streamlit Community Cloud and a Hugging Face Space exist (manual step logged to DECISIONS_NEEDED).

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=m7-app`)
```json
{
  "tests": [
    "tests/root/m7_app"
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
  ],
  "coverage": {
    "paths": [
      "app/shell/lab.py"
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
