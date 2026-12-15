# x6-upgrades: X6 swap in the lab's upgraded behavioral model, cost policy and verifier

## Owner
claude-a  (launch 3, priority 7)

## Depends on
- x3-eval
- m3-leaderboard
- m4-decision
- m6-memos
- prereg-x6-upgrades

## Goal
Replace AgentGuard's simple behavioral model, minimal cost policy and rules-only verifier with the lab's upgraded versions (leaderboard winner, calibrated three-way policy, grounded verifier) behind the same interfaces, and report the measured improvement versus launch 1 on the same pre-registered evaluation.

## Files allowed
Task focus:
- agentguard/layers/behavior.py (swap)
- agentguard/decision.py (swap)
- agentguard/layers/intent.py (swap)
- experiments/x6_upgrades.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x6-upgrades`):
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
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x6_upgrades`.
1. Interfaces unchanged with the upgrades off (the default): all X2 and X3 tests pass. With the upgrades on, the same X2 and X3 tests are run and every failure is recorded in the results file (test id and mechanism); the upgrades stay off by default while any such failure or a regression stands (REQ-11).
2. Improvement vs launch 1 (north-star catch rate at the same friction budget, latency, false blocks) is a results JSON with CIs; a null or negative result is reported as such.
3. p99 latency still under 50 ms with the upgrades on.

## Pre-registration
REQUIRED: `docs/preregistration/x6-upgrades.md` (written by cursor in task `prereg-x6-upgrades`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- none for this task

## Results files
- `results/agentguard/x6_upgrades.json` (contracts results envelope, with provenance; produced by `python experiments/x6_upgrades.py --seed 42`)

## Gate (`make gate TASK=x6-upgrades`)
```json
{
  "tests": [
    "tests/agentguard/x6_upgrades"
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
      "agentguard/layers",
      "agentguard/decision.py"
    ],
    "min": 80
  },
  "results": [
    "results/agentguard/x6_upgrades.json"
  ],
  "reproduce": "{python} experiments/x6_upgrades.py --seed 42"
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
