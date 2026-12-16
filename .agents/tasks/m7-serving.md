# m7-serving: M7 FastAPI /score with Redis online features

## Owner
cursor  (launch 4, priority 30)

## Depends on
- m2-features-parity
- m4-decision

## Goal
FastAPI service using Redis online features, docker-compose (valkey or redis 7.2 image), latency benchmark p50/p99 including feature lookup.

## Files allowed
Task focus:
- api/**
- docker-compose.yml
- Makefile
- results/serving/m7_serving.json

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/cursor/m7-serving`):
- Makefile, pyproject.toml, .github/**, .pre-commit-config.yaml, README.md, LICENSE*
- contracts/**, docs/** (ADRs, preregistration, runbooks, glossary), site/**
- app/Home.py and the shared app shell (app/shell/**), api/**, docker-compose.yml
- scripts/**, .agents/** tooling, tests/root/**
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/cursor.md`, `.agents/handoff/drafts/cursor/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/root/m7_serving`.
1. API contract tests (schema in, schema out): /score accepts a payment_attempt event (the shared schema) and returns a decision with action, probability, expected costs, features and a reason trace; invalid events get 422.
2. Features come from the Redis online store (the M2 definitions); scoring a card's second payment sees the first.
3. Latency benchmark recorded in results JSON: p50 and p99 including the feature lookup (volatile), with deterministic model and decision metrics, reproducible by seed.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/cursor/`)
- none for this task

## Results files
- `results/serving/m7_serving.json` (contracts results envelope, with provenance; produced by `python -m api.bench --seed 42`)

## Gate (`make gate TASK=m7-serving`)
```json
{
  "tests": [
    "tests/root/m7_serving"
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
      "api"
    ],
    "min": 80
  },
  "results": [
    "results/serving/m7_serving.json"
  ],
  "reproduce": "{python} -m api.bench --seed 42"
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
