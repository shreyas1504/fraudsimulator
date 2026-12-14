# m2-simulator: M2 card transaction simulator

## Owner
claude-b  (launch 2, priority 2)

## Depends on
- agent-ops

## Goal
Seeded simulator of cards, customers (spend profile, home geo, active hours), merchants (MCC, risk), devices, IPs; Poisson arrivals and lognormal amounts; attacks tagged with `scenario`: card-testing bursts, account takeover (new device, new geo, cash-out), fraud rings sharing devices/IPs, merchant collusion (refund and bust-out). Emits contracts payment_attempt events (source=card) with ground_truth.

## Files allowed
Task focus:
- fraudlab/data/simulator/{entities,behavior,attacks}.py
- configs/lab/simulator.yaml
- docs drafts: simulator datasheet draft

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2-simulator`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2_simulator`.
1. Seeded runs are identical.
2. Fraud rate, amount distribution and per-scenario counts fall within the configured tolerances.
3. Every attack type appears with its `scenario` tag.
4. Customer behavior statistics (arrival rate, amount) match the config within tolerance.
5. Events validate against the payment_attempt schema.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-006 own simulator vs public datasets only

## Results files (none)

## Gate (`make gate TASK=m2-simulator`)
```json
{
  "tests": [
    "tests/fraudlab/m2_simulator"
  ],
  "min_tests": 10,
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
      "fraudlab/data/simulator"
    ],
    "min": 80
  }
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
