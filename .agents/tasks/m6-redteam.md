# m6-redteam: M6 constrained black-box evasion attacker (card features)

## Owner
claude-b  (launch 3, priority 16)

## Depends on
- m3-leaderboard
- prereg-m6-redteam

## Goal
Black-box attacker on simulator features; only realistic features change (amount, time, merchant category, splitting a purchase); history features fixed. Budget = query count and max change. Evasion vs budget, adversarial retraining, clean-accuracy cost.

## Files allowed
Task focus:
- fraudlab/redteam/{attacker,constraints}.py
- experiments/m06_redteam.py

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m6-redteam`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m6_redteam`.
1. The attacker respects every constraint (property test).
2. Evasion rate rises as the budget grows.
3. Retraining reduces evasion at a fixed budget (or the miss is reported).

## Pre-registration
REQUIRED: `docs/preregistration/m6-redteam.md` (written by cursor in task `prereg-m6-redteam`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files
- `results/lab/m6_redteam.json` (contracts results envelope, with provenance; produced by `python experiments/m06_redteam.py --seed 42`)

## Gate (`make gate TASK=m6-redteam`)
```json
{
  "tests": [
    "tests/fraudlab/m6_redteam"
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
      "fraudlab/redteam"
    ],
    "min": 80
  },
  "results": [
    "results/lab/m6_redteam.json"
  ],
  "reproduce": "{python} experiments/m06_redteam.py --seed 42"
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
