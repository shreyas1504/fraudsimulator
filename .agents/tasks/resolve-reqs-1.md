# resolve-reqs-1: Resolve REQ-1..3: gate ruff without cache, volatile timing metrics in the determinism hash, disclosed-miss rule, X2b

## Owner
cursor  (launch 1, priority 2)

## Depends on
- agent-ops

## Goal
REQ-1 (ruff --no-cache in the gate and hooks), REQ-2 (metrics flagged volatile and named like a timing are excluded from results_hash), REQ-3 (x2-firewall test discloses the pre-registered miss instead of asserting the bound; new task x2b-intent-v2 with its own pre-registration).

## Files allowed
Task focus:
- contracts/results.py
- scripts/run_gate.py
- scripts/hook.sh
- scripts/board_spec.py
- docs/readme_headlines.yaml
- tests/root/test_results_hash.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/resolve-reqs-1`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/test_results_hash.py`, `tests/root/test_agent_ops.py`.
1. A volatile timing metric changing does not change results_hash; a non-volatile metric, a volatile non-timing metric, and removal of the volatile flag all do.
2. The ruff steps of the gate and hooks pass --no-cache.
3. The board is regenerated and x3-eval depends on x2b-intent-v2.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=resolve-reqs-1`)
```json
{
  "tests": [
    "tests/root/test_results_hash.py",
    "tests/root/test_agent_ops.py"
  ],
  "min_tests": 8,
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
