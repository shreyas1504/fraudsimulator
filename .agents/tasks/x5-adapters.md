# x5-adapters: X5 protocol adapters onto the canonical Mandate

## Owner
claude-a  (launch 2, priority 5)

## Depends on
- x2-firewall

## Goal
Adapters: AP2 first; x402 and the Agentic Commerce Protocol next. VERIFY each spec's current public state before implementing and record what you checked and when in the ADR draft (specs change; do not code from memory). schema_version + crypto-agility field, semver. Stretch: MCP server exposing check_payment.

## Files allowed
Task focus:
- agentguard/adapters/{ap2,x402,acp}.py
- tests/agentguard/x5_adapters/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x5-adapters`):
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
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x5_adapters`.
1. The same canonical Mandate round-trips through each adapter (property test).
2. Each adapter passes the identical crypto and policy test suite (one parametrized suite, three adapters).
3. An unknown schema_version is rejected cleanly (contracts.mandate.UnknownSchemaVersion); an unsupported algorithm likewise.
4. Adapter docs state which spec version/date was verified and which fields are simplified.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- ADR-022 (update with the verified spec states)
- ADR-026

## Results files (none)

## Gate (`make gate TASK=x5-adapters`)
```json
{
  "tests": [
    "tests/agentguard/x5_adapters"
  ],
  "min_tests": 12,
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
      "agentguard/adapters"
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
