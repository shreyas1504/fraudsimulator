# m4-real-data: M4 decision policy and conformal on the real datasets (REQ-12)

## Owner
claude-b  (launch 3, priority 21)

## Depends on
- m3-real-data
- m4-decision
- m4-conformal
- resolve-reqs-4

## Goal
Run M4 (calibration and three-way policy, then class-conditional conformal) on ULB and PaySim with the M3 winner of each dataset from results/lab/m3_leaderboard_real.json, exactly as the m4-decision and m4-conformal pre-registrations say (time-ordered 60/20/20, calibration fitted on validation). Probabilities from PaySim models trained on the subsample are recalibrated here, which is what M4 is for.

## Files allowed
Task focus:
- fraudlab/decision/**
- fraudlab/models/calibrate.py
- fraudlab/models/conformal.py
- experiments/m04_decision.py
- experiments/m04_conformal.py
- configs/lab/m4_real.yaml
- results/lab/m4_decision_real.json
- results/lab/m4_conformal_real.json

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m4-real-data`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m4_real_data`.
1. Both results files have ULB and PaySim parts with data_kind real, the dataset sha256, and the model (M3 winner) named per dataset; they are read from the M3 real results file, not retyped.
2. Every pre-registered threshold of m4-decision and m4-conformal is evaluated per dataset and reported as met or missed; misses are not retuned.
3. A dataset without a pinned file is skipped with a message; the simulator results are not replaced.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files
- `results/lab/m4_decision_real.json` (contracts results envelope, with provenance; produced by `python experiments/m04_decision.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_decision_real.json && python experiments/m04_conformal.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_conformal_real.json`)
- `results/lab/m4_conformal_real.json` (contracts results envelope, with provenance; produced by `python experiments/m04_decision.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_decision_real.json && python experiments/m04_conformal.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_conformal_real.json`)

## Gate (`make gate TASK=m4-real-data`)
```json
{
  "tests": [
    "tests/fraudlab/m4_real_data"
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
      "fraudlab/decision"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m4_decision_real.json",
    "results/lab/m4_conformal_real.json"
  ],
  "reproduce": "{python} experiments/m04_decision.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_decision_real.json && {python} experiments/m04_conformal.py --seed 42 --config configs/lab/m4_real.yaml --out results/lab/m4_conformal_real.json"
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
