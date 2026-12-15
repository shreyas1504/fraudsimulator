# m2b-metrics: M2b pipeline benchmark

## Owner
claude-b  (launch 2, priority 9)

## Depends on
- m2b-agent-routing
- prereg-m2b-metrics

## Goal
Measure sustained events/sec, end-to-end latency p50/p99 (event produced to feature visible in Redis), duplicates removed, late events recovered, records quarantined, backfill hash match.

## Files allowed
Task focus:
- pipeline/bench.py
- experiments/m02b_pipeline_bench.py
- results/lab/m2b_pipeline.json

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2b-metrics`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2b_metrics`.
1. Results JSON with every metric above and provenance.
2. Backfill hash match is true.
3. Targets follow docs/preregistration/m2b-metrics.md; misses are reported.

## Pre-registration
REQUIRED: `docs/preregistration/m2b-metrics.md` (written by cursor in task `prereg-m2b-metrics`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files
- `results/lab/m2b_pipeline.json` (contracts results envelope, with provenance; produced by `python experiments/m02b_pipeline_bench.py --seed 42`)

## Gate (`make gate TASK=m2b-metrics`)
```json
{
  "tests": [
    "tests/fraudlab/m2b_metrics"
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
      "pipeline/bench.py"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m2b_pipeline.json"
  ],
  "reproduce": "{python} experiments/m02b_pipeline_bench.py --seed 42"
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
