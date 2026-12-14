# m4-decision: M4 calibration and three-way expected-cost policy

## Owner
claude-b  (launch 3, priority 12)

## Depends on
- m3-leaderboard
- prereg-m4-decision

## Goal
Isotonic vs Platt calibration with reliability curves and Brier score; approve / step-up / decline expected-cost policy vs the best single threshold; Pareto curve, sensitivity heatmap over c_f and s, '$X saved per 10K' with CI. Must implement contracts.policy.DecisionPolicy so AgentGuard can adopt it (X6).

## Files allowed
Task focus:
- fraudlab/models/calibrate.py
- fraudlab/decision/{costs,policy}.py
- configs/lab/costs.yaml
- experiments/m04_decision.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m4-decision`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m4_decision`.
1. Property tests: each action's expected cost behaves correctly as fraud probability rises; the policy picks the lowest-cost action.
2. The calibration test shows reliability error under the threshold in the pre-registration.
3. The three-way policy is never worse than the best single threshold on validation.

## Pre-registration
REQUIRED: `docs/preregistration/m4-decision.md` (written by cursor in task `prereg-m4-decision`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-003 isotonic vs Platt
- ADR-004 three-way policy vs single threshold

## Results files
- `results/lab/m4_decision.json` (contracts results envelope, with provenance; produced by `python experiments/m04_decision.py --seed 42`)

## Gate (`make gate TASK=m4-decision`)
```json
{
  "tests": [
    "tests/fraudlab/m4_decision"
  ],
  "min_tests": 12,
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
      "fraudlab/decision",
      "fraudlab/models/calibrate.py"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m4_decision.json"
  ],
  "reproduce": "{python} experiments/m04_decision.py --seed 42"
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
