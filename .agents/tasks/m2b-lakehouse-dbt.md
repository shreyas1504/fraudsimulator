# m2b-lakehouse-dbt: M2b bronze/silver/gold in DuckDB with dbt

## Owner
claude-b  (launch 2, priority 5)

## Depends on
- m2b-streaming

## Goal
Bronze/silver/gold Parquet layers; dbt-duckdb models for dedup on event_id, schema enforcement, late-event routing by watermark, and gold features/labels with realistic chargeback delay; dbt tests and docs lineage.

## Files allowed
Task focus:
- dbt/**
- pipeline/lakehouse.py
- lake/ (git-ignored)

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2b-lakehouse-dbt`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2b_lakehouse_dbt`.
1. All dbt tests pass (unique, not_null, accepted_values, custom range tests).
2. Silver has exactly the unique event ids; duplicates removed count is reported; late events land in the correct partition.
3. Gold labels respect the chargeback delay (no label visible before its delay).

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-013 DuckDB+Parquet
- ADR-014 plain Parquet vs Iceberg/Delta
- ADR-015 dbt

## Results files (none)

## Gate (`make gate TASK=m2b-lakehouse-dbt`)
```json
{
  "tests": [
    "tests/fraudlab/m2b_lakehouse_dbt"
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
      "pipeline/lakehouse.py"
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
