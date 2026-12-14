# agent-ops: agent-ops: contracts, board, scripts, ownership hook, CI gate, worktrees

## Owner
cursor  (launch 0, priority 0)

## Depends on
- m0-foundation

## Goal
The multi-agent operating system: contracts, board and cards, claim/next/done/block scripts, ownership check, run_agent.sh, worker prompts.

## Files allowed
Task focus:
- (see goal)

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/agent-ops`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_contracts.py`, `tests/root/test_agent_ops.py`.
1. tests/root/test_contracts.py
2. tests/root/test_agent_ops.py

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=agent-ops`)
```json
{
  "tests": [
    "tests/root/test_contracts.py",
    "tests/root/test_agent_ops.py"
  ],
  "min_tests": 60,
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
