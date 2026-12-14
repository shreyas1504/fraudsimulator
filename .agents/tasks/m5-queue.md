# m5-queue: M5 analyst queue simulator

## Owner
claude-b  (launch 3, priority 15)

## Depends on
- m2-simulator
- prereg-m5-queue

## Goal
heapq discrete-event simulation: N analysts clear mu alerts per hour with a 24 h deadline; FIFO vs probability vs expected $ loss ordering; backlog, p50/p95 time to review, $ caught within 24 h, expired alerts; staffing curve.

## Files allowed
Task focus:
- fraudlab/queue/{des,policies}.py
- experiments/m05_queue.py
- configs/lab/queue.yaml

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m5-queue`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m5_queue`.
1. Tests against a known queueing result (an M/M/c queue's average wait matches theory within tolerance).
2. Deadline accounting and correct ordering for each policy.

## Pre-registration
REQUIRED: `docs/preregistration/m5-queue.md` (written by cursor in task `prereg-m5-queue`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-010 heapq discrete-event simulation vs SimPy

## Results files
- `results/lab/m5_queue.json` (contracts results envelope, with provenance; produced by `python experiments/m05_queue.py --seed 42`)

## Gate (`make gate TASK=m5-queue`)
```json
{
  "tests": [
    "tests/fraudlab/m5_queue"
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
      "fraudlab/queue"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m5_queue.json"
  ],
  "reproduce": "{python} experiments/m05_queue.py --seed 42"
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
