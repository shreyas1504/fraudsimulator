# m2-features-parity: M2 behavioral features in DuckDB (offline) and Redis (online) with parity test

## Owner
claude-b  (launch 2, priority 3)

## Depends on
- m2-simulator

## Goal
Velocity features defined once in features/definitions.py (tx per card in 1h and 24h, distinct devices per card in 24h, amount vs card's 30-day median). Offline with DuckDB window queries; online with Redis sorted sets (ZADD by event time, ZCOUNT over the window). CI uses fakeredis. Pin down window boundary inclusivity, ties on equal timestamps, late events.

## Files allowed
Task focus:
- fraudlab/features/{definitions,offline_duckdb,online_redis}.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2-features-parity`):
- `fraudlab/**`
- `streaming/**`
- `pipeline/**`
- `dbt/**`
- `tests/fraudlab/**`
- `experiments/m*`
- `experiments/m*/**`
- `configs/lab/**`
- `results/lab/**`
- `mk/lab.mk`
- `docker-compose.lab.yml`
- `app/pages/lab_*`
- `app/pages/lab_*/**`
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/claude-b.md`, `.agents/handoff/drafts/claude-b/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2_features_parity`.
1. Unit tests on hand-built mini sequences cover window boundaries, same-timestamp ties and late events.
2. The parity test replays the full simulator stream through Redis (fakeredis) and reports 0 mismatches vs DuckDB.
3. Hypothesis property tests: velocity count is never negative; features are invariant to input order of equal timestamps.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-018 Redis sorted sets vs Feast

## Results files
- `results/lab/m2_parity.json` (contracts results envelope, with provenance; produced by `python experiments/m02_parity.py --seed 42`)

## Gate (`make gate TASK=m2-features-parity`)
```json
{
  "tests": [
    "tests/fraudlab/m2_features_parity"
  ],
  "min_tests": 10,
  "regression": [
    "tests/fraudlab"
  ],
  "lint": [
    "fraudlab",
    "tests/fraudlab",
    "experiments",
    "streaming",
    "pipeline"
  ],
  "coverage": {
    "paths": [
      "fraudlab/features"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m2_parity.json"
  ],
  "reproduce": "{python} experiments/m02_parity.py --seed 42"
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
