# m4-conformal: M4 conformal false-alert control

## Owner
claude-b  (launch 3, priority 13)

## Depends on
- m4-decision
- prereg-m4-conformal

## Goal
Class-conditional split conformal on legitimate calibration scores (threshold = ceil((n+1)(1-alpha))-th order statistic); empirical false-alert rate over 1,000 splits; a drift failure demo.

## Files allowed
Task focus:
- fraudlab/models/conformal.py
- experiments/m04_conformal.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m4-conformal`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m4_conformal`.
1. The empirical false-alert rate stays within alpha plus Monte Carlo tolerance over 1,000 splits.
2. Under simulated drift the guarantee visibly breaks (the demo is a test with a recorded result).

## Pre-registration
REQUIRED: `docs/preregistration/m4-conformal.md` (written by cursor in task `prereg-m4-conformal`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-008 class-conditional split conformal vs tuned threshold

## Results files
- `results/lab/m4_conformal.json` (contracts results envelope, with provenance; produced by `python experiments/m04_conformal.py --seed 42`)

## Gate (`make gate TASK=m4-conformal`)
```json
{
  "tests": [
    "tests/fraudlab/m4_conformal"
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
      "fraudlab/models/conformal.py"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m4_conformal.json"
  ],
  "reproduce": "{python} experiments/m04_conformal.py --seed 42"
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
