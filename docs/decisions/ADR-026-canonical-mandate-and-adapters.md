# ADR-026: One canonical mandate schema; protocols plug in through adapters

- Status: accepted
- Date: 2026-12-14
- Task: x2-firewall

## Context
Agent payment protocols differ (AP2 intent and cart mandates, x402 per-request payments, ACP checkout sessions,
card-network agent tokens) and their specifications are still changing. A firewall written against one of them
would need rewriting for each.

## Options considered
- One canonical schema plus an adapter per protocol.
- Code the firewall directly to AP2.
- Support every protocol natively inside each layer.

## Decision
Every layer reads only `contracts.mandate.Mandate` (intent or cart) plus a context dict built from a payment
event. That schema is hash-locked in `contracts/`. `Firewall.check` accepts mandates or their dicts, and anything
malformed becomes a decline with an `L1/malformed` reason, never an exception. Protocol specifics live in adapters
(`agentguard/adapters/`), each mapping native fields where the protocol has them, carrying the rest and the
signature in one `agentguard_auth` block, rejecting values that disagree, and declaring what it simplified.

Specifications were read from the primary repositories on 2026-12-14: AP2 v0.2.0 (SD-JWT mandates replaced the
v0.1 intent and cart), x402 version 2, and the ACP specification dated 2026-04-17. Details are in the module
`SPEC` constants of each adapter.

## Why not the others
- Coding to AP2 alone breaks on the next spec change and cannot evaluate x402 or ACP.
- Native support in every layer multiplies the test surface and makes the benchmark protocol-specific.

## Evidence
- Adapters round-trip every canonical mandate and decisions are identical via an adapter or directly:
  `tests/agentguard/x5_adapters`; adapter code in `agentguard/adapters/`.
- Tampering with a native amount breaks the canonical signature, caught by L1:
  [`results/agentguard/x2_latency.json#metrics.l1_reject_rate_mutated`](../../results/agentguard/x2_latency.json).
- The contract lock: `contracts/schemas.lock.json`; the contract version history is in `contracts/__init__.py`.

## Consequences
- Layers, tests, the benchmark and the decision log are protocol-agnostic.
- Each adapter has to be honest about lost information (x402 has no user-signed intent, so its adapter
  synthesises one from the resource policy and L1 checks what x402 actually signs).
- A protocol feature with no canonical field needs a contract change, which goes through the integrator.

## Revisit when
A protocol's signed objects can no longer be expressed as an intent plus a cart, or a second protocol converges
on the same shape and an adapter becomes unnecessary.
