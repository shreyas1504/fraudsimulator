# ADR-022: Model AP2-style signed mandates; other protocols are adapters

- Status: accepted
- Date: 2026-12-14
- Task: x1-agent-sim

## Context
AgentGuard has to judge an agent payment before money moves. There are three candidate shapes for "an agent is
allowed to pay": AP2-style signed mandates (a user-signed intent plus a cart bound to it), x402 (an HTTP 402
challenge and a per-request payment), and card-network agent tokens (a scoped network token). The simulator
needs one canonical shape to generate ground truth against, and X5 maps each protocol onto it.

## Options considered
- AP2-style intent and cart mandates as the canonical shape.
- x402 per-request payments as the canonical shape.
- Card-network agent tokens as the canonical shape.

## Decision
Model AP2-style intent and cart mandates exactly as frozen in `contracts/mandate.py`.
- The user's wallet signs an intent (description, per-payment limit, currency, categories, merchant allowlist,
  cumulative cap, optional maximum payments, expiry, nonce).
- For each payment the wallet signs a cart whose `intent_mandate_hash` is the hash of the intent. Both are signed
  by the user's key, so a fooled agent still produces validly signed carts: signatures prove who authorised, not
  whether it matches what the user meant.
- Every intent carries a cumulative cap, and about half also carry a maximum number of payments, so the cap's
  presence does not leak the label for split-purchase attacks.

x402 and card-network tokens are adapters onto this shape (X5).

Deliberate simplifications: one currency per run; no credential-provider round trip (signing is in process);
benign retries use a fresh cart mandate, so re-sending an identical mandate is always a replay; page content the
agent read travels as session observations, not in the event contract, with the `injected` flag stripped from the
firewall's view.

## Why not the others
- x402 has no user-signed intent or budget, so intent-versus-cart attacks cannot even be expressed.
- Network tokens carry scope but no description of what the user meant, so the L3 question cannot be asked.

## Evidence
- The frozen contract and its lock: `contracts/mandate.py`, `contracts/schemas.lock.json`.
- The simulator sample generated from it: [`results/agentguard/x1_sim_sample.jsonl`](../../results/agentguard/x1_sim_sample.jsonl).
- Adapters round-trip every canonical mandate (`tests/agentguard/x5_adapters`) and decisions are identical via an
  adapter or directly; spec versions checked are listed in [ADR-026](ADR-026-canonical-mandate-and-adapters.md).
- Attack catch rates by layer on this shape: `results/agentguard/x3_eval.json#metrics.per_attack_catch_rate`.

## Consequences
- L1 can be exact (signature, binding, nonce, expiry); everything semantic falls to L2 to L4.
- If AP2's published schema diverges further, only the adapter changes, not the simulator.
- Our events carry no processor outcome, so idempotency-key behaviour of real systems is out of scope.

## Revisit when
AP2, x402 or ACP publish a stable signed-cart format that differs materially from the canonical shape.
