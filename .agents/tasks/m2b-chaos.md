# m2b-chaos: M2b chaos test: kill the consumer mid-batch

## Owner
claude-b  (launch 2, priority 10)

## Depends on
- m2b-streaming
- m2b-lakehouse-dbt

## Goal
One chaos scenario: kill the bronze consumer mid-batch, restart, replay; prove no loss and no double counting in silver. Runbook entry draft for each Dagster check.

## Files allowed
Task focus:
- streaming/chaos.py
- tests/fraudlab/m2b_chaos/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2b-chaos`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2b_chaos`.
1. Killing the consumer mid-batch and restarting gives exactly-once results in silver (no loss, no duplicates), asserted against the fake broker in CI and Kafka in the integration test.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=m2b-chaos`)
```json
{
  "tests": [
    "tests/fraudlab/m2b_chaos"
  ],
  "min_tests": 5,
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
      "streaming/chaos.py"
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
