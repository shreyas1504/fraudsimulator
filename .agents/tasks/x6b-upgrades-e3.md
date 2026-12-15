# x6b-upgrades-e3: X6b upgrades re-tested on a fresh split E3 with the three pre-registered fixes

## Owner
claude-a  (launch 3, priority 8)

## Depends on
- x6-upgrades
- prereg-x6b-upgrades-e3

## Goal
X6 was a pre-registered regression on E2 (REQ-11), so its upgrades stay off. Fix the three mechanisms found in the X6 lab notebook, each fixed in the X6b pre-registration before any run: rule-floor step-ups counted separately in the friction budget, the isotonic calibrator fitted at a stated deployment base rate instead of the 77%-fraud calibration split, and monotone constraints on the XGBoost risk features. Evaluate once on a new split E3 with new seeds; E2 is never reused.

## Files allowed
Task focus:
- agentguard/layers/l4_behavior.py
- agentguard/decision.py
- agentguard/layers/l3_intent.py
- experiments/x6b_upgrades_e3.py
- results/agentguard/x6b_upgrades_e3.json

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x6b-upgrades-e3`):
- `agentguard/**`
- `tests/agentguard/**`
- `experiments/x*`
- `experiments/x*/**`
- `configs/agentguard/**`
- `results/agentguard/**`
- `mk/product.mk`
- `app/pages/agent_*`
- `app/pages/agent_*/**`
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/claude-a.md`, `.agents/handoff/drafts/claude-a/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x6b_upgrades_e3`.
1. The E3 split is generated with seeds not used by X3 or X6 and is committed (manifest with hashes) before any upgrade code changes.
2. Each of the three fixes is a unit-tested rule fixed by the pre-registration; nothing is chosen on E3.
3. With the upgrades off every X2 and X3 test passes; with them on, the X2 and X3 tests pass or each failure is recorded.
4. The results file reports non-inferiority, improvement, confirmations, false blocks and p99 latency against launch 1 on E3, with CIs; a regression is reported as one.

## Pre-registration
REQUIRED: `docs/preregistration/x6b-upgrades-e3.md` (written by cursor in task `prereg-x6b-upgrades-e3`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- none for this task

## Results files
- `results/agentguard/x6b_upgrades_e3.json` (contracts results envelope, with provenance; produced by `python experiments/x6b_upgrades_e3.py --seed 42`)

## Gate (`make gate TASK=x6b-upgrades-e3`)
```json
{
  "tests": [
    "tests/agentguard/x6b_upgrades_e3"
  ],
  "min_tests": 10,
  "regression": [
    "tests/agentguard"
  ],
  "lint": [
    "agentguard",
    "tests/agentguard",
    "experiments"
  ],
  "coverage": {
    "paths": [
      "agentguard/decision.py"
    ],
    "min": 80
  },
  "results": [
    "results/agentguard/x6b_upgrades_e3.json"
  ],
  "reproduce": "{python} experiments/x6b_upgrades_e3.py --seed 42"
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
