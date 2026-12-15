# m5-queue-rerun: M5 analyst queue: rerun with the amended validity check (REQ-9)

## Owner
claude-b  (launch 3, priority 18)

## Depends on
- m5-queue
- resolve-reqs-4

## Goal
Implement the validity check exactly as in amendment A1 of docs/preregistration/m5-queue.md (5 independent runs of 2,000,000 arrivals, 10,000 warm-up, validity seeds 4000 to 4004, mean signed relative error within +/-5% of Erlang-C at utilisation 0.5, 0.8 and 0.95), then rerun the experiment and report the policy results. If validity still fails, report that and no policy result. A miss at utilisation 1.0 is published as a miss.

## Files allowed
Task focus:
- fraudlab/queue/**
- experiments/m05_queue.py
- configs/lab/queue.yaml
- results/lab/m5_queue.json
- results/lab/figures/m5_queue.png

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m5-queue-rerun`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m5_queue_rerun`.
1. The validity check follows amendment A1 (run counts, arrivals, warm-up, seeds, pass rule) and the config pins them; a test fails if any of them is changed.
2. The results file records each validity run's signed error, the mean and its standard error, and the amendment id it was run under.
3. Policy seeds stay 2000 to 2099 and criteria 2 to 4 are evaluated unchanged; the withheld-table logic only applies when the amended validity check fails.
4. The rerun overwrites results/lab/m5_queue.json; the earlier failed official run stays in git history and is quoted in the amendment.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files
- `results/lab/m5_queue.json` (contracts results envelope, with provenance; produced by `python experiments/m05_queue.py --seed 42`)

## Gate (`make gate TASK=m5-queue-rerun`)
```json
{
  "tests": [
    "tests/fraudlab/m5_queue_rerun"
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
