# x2-firewall: X2 layered firewall with 3-line SDK

## Owner
claude-a  (launch 1, priority 3)

## Depends on
- x1-agent-sim
- prereg-x2-firewall

## Goal
L1 crypto (signature, nonce replay cache, expiry, cart-hash binding), L2 policy-as-code YAML, L3 rules-first intent verifier (LLM judge optional, template fallback), L4 behavioral model on in-process agent-session features; minimal expected-cost approve/step-up/decline policy; reason trace on every decision; hash-chained tamper-evident decision log; pluggable StateStore (memory default, Redis optional via fakeredis in tests). SDK: `from agentguard import Firewall; fw = Firewall.default(); fw.check(mandate, cart, context)`.

## Files allowed
Task focus:
- agentguard/{firewall,decision,decision_log,mandate}.py
- agentguard/layers/**
- agentguard/state/**
- agentguard/policy.yaml + schema
- configs/agentguard/policy.yaml
- tests/agentguard/x2_firewall/**

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-a/x2-firewall`):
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
Write these FIRST (failing), then build. Tests live in `tests/agentguard/x2_firewall`.
1. Signature, replay, expiry and hash-binding tests: every tampered mandate rejected, every valid one accepted (Hypothesis property tests with random mutations).
2. Policy rules: unit tests per rule, including the split-purchase cumulative case (each fits the limit, together exceed it).
3. Intent verifier catches 100% of planted mismatches in a fixed test set. Its false-mismatch rate on the frozen benign fixture is measured and DISCLOSED, not asserted: the test checks that results/agentguard/x2_latency.json carries intent_false_mismatch_rate with its Wilson CI and a boolean preregistered_thresholds_met.intent_false_mismatch equal to (rate <= the 0.01 bound in docs/preregistration/x2-firewall.md). A miss is a recorded result (the pre-registration forbids retuning against the frozen fixtures); the integrator fills the pre-registration Result section.
4. Every decision (approve, step_up, decline) carries a non-empty reason trace naming the layer that fired (validates against contracts decision schema).
5. Hash-chained log: any edit, deletion or reorder of a past entry is detected by verify(); property test over random tampering.
6. StateStore contract tests run against both the memory store and a fakeredis store (identical behaviour).
7. Works with zero API keys; the LLM judge is a plug-in whose absence is the default and is covered by a test.
8. p99 decision latency measured on 10k benign + attack decisions is under 50 ms (excluding any LLM call); the measured value is written to results/agentguard/x2_latency.json with provenance. Latency metrics carry `"volatile": true` so the determinism hash ignores their measured value (contracts.results.results_hash); every other metric must still be byte-identical across two runs.
9. SDK example from the README (3 lines) runs as a doctest/test.

## Pre-registration
REQUIRED: `docs/preregistration/x2-firewall.md` (written by cursor in task `prereg-x2-firewall`). Do not run the experiment until that task is done on main; the file must not change after your results exist. Fill its `## Result` section only via the integrator's review.

## ADRs (drafts go to `.agents/handoff/drafts/claude-a/`)
- ADR-024 rules-first intent verifier, LLM only for ambiguous matches
- ADR-026 canonical mandate schema plus adapters
- ADR-027 hash-chained decision log vs plain logging

## Results files
- `results/agentguard/x2_latency.json` (contracts results envelope, with provenance; produced by `python experiments/x2_latency.py --seed 42`)

## Gate (`make gate TASK=x2-firewall`)
```json
{
  "tests": [
    "tests/agentguard/x2_firewall"
  ],
  "min_tests": 25,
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
      "agentguard/firewall.py",
      "agentguard/layers",
      "agentguard/decision.py",
      "agentguard/decision_log.py",
      "agentguard/state"
    ],
    "min": 80
  },
  "results": [
    "results/agentguard/x2_latency.json"
  ],
  "reproduce": "{python} experiments/x2_latency.py --seed 42",
  "commands": [
    [
      "{python}",
      "scripts/gen_readme.py",
      "--require",
      "results/agentguard/x2_latency.json"
    ]
  ]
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
