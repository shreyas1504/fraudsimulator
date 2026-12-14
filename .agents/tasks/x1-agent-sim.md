# x1-agent-sim: X1 agent commerce simulator

## Owner
claude-a  (launch 1, priority 1)

## Depends on
- agent-ops
- contracts-v1-1

## Goal
In-process, seeded simulator: users issue Ed25519-signed intent mandates, agents shop simulated merchants, build cart mandates bound to the intent by hash, and pay. Benign sessions plus the 7 attack types (prompt injection hidden in a merchant page, mandate tampering, replay, hijacked credentials, scope creep via split purchases, typosquatted merchant, runaway retry loop), each with ground truth and taxonomy tags (contracts.events.ATTACK_TAXONOMY). Emits `payment_attempt` events (source=agent).

## Files allowed
Task focus:
- agentguard/mandate_keys.py (key generation, sign)
- agentguard/sim/** (agents, merchants, users, attacks/ packs)
- configs/agentguard/sim.yaml
- experiments/x1_sim_sample.py (writes the small sample used by the app)

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x1-agent-sim`):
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
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x1_agent_sim`.
1. Seeded runs are identical (same seed => byte-identical event stream hash; different seed => different).
2. Every emitted event and mandate validates against contracts schemas (payment_attempt, mandate).
3. Every one of the 7 attack types is generated, each event carries ground_truth.attack_type and the taxonomy tags from contracts.events.ATTACK_TAXONOMY; benign sessions carry is_fraud=false.
4. Signatures: valid mandates verify with the user's public key; the cart's intent_mandate_hash equals Mandate.hash() of the intent.
5. Attack parameters (rates, amounts) come from configs/agentguard/sim.yaml; fraud mix within configured tolerance over 10k sessions.
6. The generator only emits simulated sessions against simulated merchants (a test asserts all merchant ids end in .example).
7. Throughput: >= 2,000 sessions per second on a laptop (bench test, loose bound).
8. Each attack type has 5 generator variants; every attack event carries ground_truth.variant in 1..5 (contracts 1.1.0). X3's pre-registration holds variants 4 and 5 out of development, so the generator must support selecting variants by id.
9. When X1's gate is done, tag the merge commit `x1-frozen` (git tag x1-frozen): the generators are frozen from then on (X3 pre-registration).

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- ADR-022 which agent payment spec to model (AP2 vs x402 vs card-network tokens) and what we simplify
- ADR-023 Ed25519 vs ECDSA for mandate signatures

## Results files (none)

## Gate (`make gate TASK=x1-agent-sim`)
```json
{
  "tests": [
    "tests/agentguard/x1_agent_sim"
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
      "agentguard/sim",
      "agentguard/mandate_keys.py"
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
