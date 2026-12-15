# m3-real-data: M3 leaderboard on ULB and PaySim (REQ-12)

## Owner
claude-b  (launch 3, priority 20)

## Depends on
- m3-leaderboard
- resolve-reqs-4

## Goal
Run the pre-registered M3 leaderboard on ULB and PaySim as well as the simulator, under amendment A1 of docs/preregistration/m3-leaderboard.md: PaySim training rows are reduced after the time split to all frauds plus 20 legitimate rows per fraud (seed 42), for every model alike; validation and test are used in full. Budget: the whole run should take under 60 minutes on the owner's machine; if it cannot, mark the task blocked with the measured time, do not change the rule.

## Files allowed
Task focus:
- fraudlab/models/zoo.py
- fraudlab/eval/leaderboard.py
- fraudlab/data/paysim.py
- fraudlab/data/ulb.py
- experiments/m03_leaderboard.py
- configs/lab/m3_real.yaml
- results/lab/m3_leaderboard_real.json
- results/lab/figures/m3_leaderboard_real.png

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m3-real-data`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m3_real_data`.
1. A test checks the PaySim rule on a small frame: all train frauds kept, legitimate rows at 20 per fraud, deterministic for the seed, validation and test untouched, split made before subsampling.
2. results/lab/m3_leaderboard_real.json has ULB, PaySim and simulator parts with data_kind per part, the dataset sha256 from data/manifest.json, train row counts before and after, and the PaySim rows labelled as trained on a subsample.
3. Every pre-registered threshold (1 to 5) is evaluated per dataset and reported as met or missed; misses are not retuned. The simulator part must equal the merged simulator results for the same seed.
4. Missing data skips cleanly with a message; real-data tests skip when the files are absent.
5. The winner per dataset is written to the results file for M4 to read.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files
- `results/lab/m3_leaderboard_real.json` (contracts results envelope, with provenance; produced by `python experiments/m03_leaderboard.py --seed 42 --config configs/lab/m3_real.yaml --out results/lab/m3_leaderboard_real.json --figure results/lab/figures/m3_leaderboard_real.png`)

## Gate (`make gate TASK=m3-real-data`)
```json
{
  "tests": [
    "tests/fraudlab/m3_real_data"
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
      "fraudlab/data/paysim.py"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m3_leaderboard_real.json"
  ],
  "reproduce": "{python} experiments/m03_leaderboard.py --seed 42 --config configs/lab/m3_real.yaml --out results/lab/m3_leaderboard_real.json --figure results/lab/figures/m3_leaderboard_real.png"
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
