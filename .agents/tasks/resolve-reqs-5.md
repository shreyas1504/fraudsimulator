# resolve-reqs-5: Resolve REQ-10 and REQ-11: single-file coverage by path, x6 acceptance with the upgrades on, X6b

## Owner
cursor  (launch 2, priority 26)

## Depends on
- agent-ops

## Goal
REQ-10 (the gate measures a single-file coverage path through a generated coverage config, never by importing the module), REQ-11 (x6 acceptance 1 records failures with the upgrades on, x6 pre-registration Result filled with the regression, new pre-registered task x6b-upgrades-e3).

## Files allowed
Task focus:
- scripts/run_gate.py
- scripts/board_spec.py
- scripts/build_board.py
- docs/preregistration/x6-upgrades.md
- .gitignore
- tests/root/test_resolve_reqs_5.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/resolve-reqs-5`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_resolve_reqs_5.py`, `tests/root/test_run_gate_cov.py`.
1. A card listing a file measures that file by path: covered passes, barely covered fails, never imported counts as 0% (not 'no data'), siblings are not counted, and NumPy tests collect (the REQ-10 reproduction).
2. Directory-only cards get the same flags as before.
3. The data/raw symlink the merge queue puts in its clean worktree is ignored by git, so the clean-tree check passes.
4. The x6 card's acceptance 1 is 'unchanged with the upgrades off; failures with them on recorded', the x6 Result says missed with the regression, and x6b-upgrades-e3 exists with its own pre-registration task.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=resolve-reqs-5`)
```json
{
  "tests": [
    "tests/root/test_resolve_reqs_5.py",
    "tests/root/test_run_gate_cov.py"
  ],
  "min_tests": 15,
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
