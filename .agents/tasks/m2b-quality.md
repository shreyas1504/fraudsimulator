# m2b-quality: M2b Pandera data contracts and quarantine

## Owner
claude-b  (launch 2, priority 6)

## Depends on
- m2b-lakehouse-dbt

## Goal
Pandera contracts at ingestion plus asset checks for null rates, amount ranges, freshness, row-count anomalies and label delay; failing records go to a quarantine table instead of breaking the run.

## Files allowed
Task focus:
- streaming/schemas.py
- pipeline/checks/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2b-quality`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2b_quality`.
1. Pandera rejects deliberately corrupted fixtures (one per rule).
2. A bad batch lands in quarantine and the run still completes.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-016 Pandera vs Great Expectations

## Results files (none)

## Gate (`make gate TASK=m2b-quality`)
```json
{
  "tests": [
    "tests/fraudlab/m2b_quality"
  ],
  "min_tests": 8,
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
      "streaming/schemas.py",
      "pipeline/checks"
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
