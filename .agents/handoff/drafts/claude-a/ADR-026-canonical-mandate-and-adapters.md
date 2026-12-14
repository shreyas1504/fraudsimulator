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

## X5: specs verified before implementing (2026-12-14)
Read from the primary repositories (spec text, JSON schemas, OpenAPI), not from memory:
- **AP2 v0.2.0**: github.com/google-agentic-commerce/AP2, tag v0.2.0 (b4587ac, released
  2026-04-28), HEAD e1ea56d. v0.2 *replaced* v0.1's IntentMandate / CartMandate with SD-JWT
  mandates (`mandate.payment.open.1`, `mandate.checkout.open.1`, `mandate.payment.1`,
  `mandate.checkout.1`). The open Payment Mandate's `payment.amount_range.max` (integer minor
  units) is the only user-signed spending ceiling among the three protocols. Spec ambiguity:
  `payment.budget.max` is typed `number` and the docs example writes `1000.00`.
- **x402, x402Version 2**: canonical repo moved to github.com/x402-foundation/x402 (HEAD 7150f11;
  spec files 19b059c, 2026-12-09; SDKs v2.34.0); coinbase/x402 is a development fork. v2 renamed
  the headers (`PAYMENT-REQUIRED`, `PAYMENT-SIGNATURE`, `PAYMENT-RESPONSE`), `maxAmountRequired`
  -> `amount`, CAIP-2 networks, `accepted` in the payload. No intent or budget: per-request only.
- **ACP 2026-04-17**: github.com/agentic-commerce-protocol/agentic-commerce-protocol (no tags;
  dated folder spec/2026-04-17, last changed 17adf49 on 2026-06-15; HEAD 7fdd78d). Checkout
  sessions plus a delegated-payment `allowance` (one-time, one session, one merchant,
  PSP-tokenised, not user-signed). OpenAPI `API-Version` examples are stale vs the changelog.

Implementation (agentguard/adapters/): each adapter maps native fields where the protocol has
them and reads them back from there (tampering with a native amount breaks the canonical
Ed25519 signature, caught by L1); everything else, plus the signature, `schema_version`, `alg`
and the adapter's semver, travels in one `agentguard_auth` block (crypto agility). Values
carried twice must agree or the payload is rejected. Each module's `SPEC` lists what was
simplified (no SD-JWT/ES256, no EIP-712, empty ACP fulfillment, simulated network/instrument)
and what has no equivalent. 40 tests: round-trip property, one crypto+policy suite across all
three adapters, version/algorithm rejection, spec records.
