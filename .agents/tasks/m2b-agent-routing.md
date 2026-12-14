# m2b-agent-routing: M2b route AgentGuard agent events through the same pipeline

## Owner
claude-b  (launch 2, priority 8)

## Depends on
- m2b-dagster
- x1-agent-sim

## Goal
X1's agent sessions (payment_attempt, source=agent) flow through the stream, bronze, silver and gold exactly like card events (one event schema, one pipeline).

## Files allowed
Task focus:
- streaming/**
- pipeline/**
- dbt/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2b-agent-routing`):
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
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2b_agent_routing`.
1. Every one of the 7 attack types is produced, flows through the pipeline and appears in gold with ground truth intact.
2. Agent and card events share silver/gold tables distinguished by `source`.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- none for this task

## Results files (none)

## Gate (`make gate TASK=m2b-agent-routing`)
```json
{
  "tests": [
    "tests/fraudlab/m2b_agent_routing"
  ],
  "min_tests": 6,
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
      "pipeline"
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
