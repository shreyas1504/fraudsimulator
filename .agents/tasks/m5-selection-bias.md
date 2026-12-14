# m5-selection-bias: M5 hidden label bias from the feedback loop

## Owner
claude-b  (launch 3, priority 14)

## Depends on
- m2-simulator
- prereg-m5-selection-bias

## Goal
Rounds of a legacy model flagging top-k alerts, only reviewed alerts get labels, unreviewed fraud surfaces later as chargebacks for a fraction q. Compare naive, 1% random exploration, and IPW (clipped and self-normalized) against ground truth.

## Files allowed
Task focus:
- fraudlab/bias/{feedback_loop,ipw}.py
- experiments/m05_selection_bias.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m5-selection-bias`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m5_selection_bias`.
1. On simulated data with known propensities, the IPW estimate is unbiased within its CI and the naive estimate is not.
2. The variance cost of IPW (and clipped / self-normalized variants) is reported.

## Pre-registration
REQUIRED: `docs/preregistration/m5-selection-bias.md` (written by cursor in task `prereg-m5-selection-bias`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-007 exploration + IPW vs naive vs doubly robust

## Results files
- `results/lab/m5_selection_bias.json` (contracts results envelope, with provenance; produced by `python experiments/m05_selection_bias.py --seed 42`)

## Gate (`make gate TASK=m5-selection-bias`)
```json
{
  "tests": [
    "tests/fraudlab/m5_selection_bias"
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
      "fraudlab/bias"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m5_selection_bias.json"
  ],
  "reproduce": "{python} experiments/m05_selection_bias.py --seed 42"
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
