# ADR-026: One canonical mandate schema; protocols plug in through adapters

- Status: proposed (draft by claude-a, X2; X5 implements the adapters)
- Context task: x2-firewall

## Context
Agent payment protocols differ (AP2 intent and cart mandates, x402 per-request payments, ACP
checkout sessions, card-network agent tokens). A firewall written against any one of them would
need rewriting for each.

## Decision
- Every layer reads only `contracts.mandate.Mandate` (intent or cart) plus a context dict built
  from a `payment_attempt` event (`agentguard.firewall.context_from_event`). That schema is
  hash-locked in `contracts/` and owned by the integrator.
- `Firewall.check(intent, cart, context)` accepts `Mandate` objects or their dicts. Anything
  malformed becomes a decline with an `L1/malformed` reason, never an exception.
- Protocol specifics live in adapters (X5): each maps a native payload to a canonical intent and
  cart, and declares what it cannot express (for example x402 has no user-signed intent, so the
  adapter synthesises one from the resource policy and L1 checks what x402 actually signs).

## Consequences
- Layers, tests, the benchmark and the decision log are protocol-agnostic.
- Each adapter has to be honest about lost information; a test per adapter asserts round trips
  and states which checks do not apply.
- A protocol feature with no canonical field needs a contract change (request to the integrator).
