# m1-real-ulb: M1 rerun on the real ULB credit-card data (REQ-12)

## Owner
claude-b  (launch 3, priority 19)

## Depends on
- m1-leaky-vs-honest
- resolve-reqs-4

## Goal
Evaluate the five pre-registered M1 conditions on the real ULB file (data/raw/creditcard.csv, pinned in data/manifest.json), exactly as docs/preregistration/m1-leaky-vs-honest.md already says. The simulator result is not replaced.

## Files allowed
Task focus:
- fraudlab/eval/m1.py
- fraudlab/data/ulb.py
- experiments/m01_leaky_vs_honest.py
- configs/lab/m1.yaml
- results/lab/m1_leaky_vs_honest_ulb.json
- results/lab/figures/m1_waterfall_ulb.png

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m1-real-ulb`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m1_real_ulb`.
1. `--data ulb` writes results/lab/m1_leaky_vs_honest_ulb.json with data_kind `real`, the file's sha256 equal to data/manifest.json, and the same metric keys as the simulator file.
2. All five pre-registered conditions are evaluated and reported as met or missed; nothing is retuned after seeing them. The ablation order is unchanged.
3. Missing data skips with a message (CI has no ULB file); the test that needs the real file is marked to skip, never to pass.
4. Two runs give the same results hash.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files
- `results/lab/m1_leaky_vs_honest_ulb.json` (contracts results envelope, with provenance; produced by `python experiments/m01_leaky_vs_honest.py --seed 42 --data ulb`)

## Gate (`make gate TASK=m1-real-ulb`)
```json
{
  "tests": [
    "tests/fraudlab/m1_real_ulb"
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
      "fraudlab/eval/m1.py"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m1_leaky_vs_honest_ulb.json"
  ],
  "reproduce": "{python} experiments/m01_leaky_vs_honest.py --seed 42 --data ulb"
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
