# ADR-022: Which agent payment spec the simulator models, and what it simplifies

- Status: proposed (draft by claude-a, X1)
- Context task: x1-agent-sim

## Context
AgentGuard has to judge agent payments before money moves. There are three candidate shapes for
"an agent is allowed to pay": AP2-style signed mandates (a user-signed intent plus a cart bound to
it), x402 (HTTP 402 challenge and a per-request payment), and card-network agent tokens (a scoped
network token the agent presents). The simulator needs one canonical shape to generate ground
truth against, and X5 maps each protocol onto it.

## Decision
Model **AP2-style intent and cart mandates**, exactly as frozen in `contracts/mandate.py`:
- The user's wallet signs an **intent** (description, per-payment limit, currency, categories,
  merchant allowlist, cumulative cap, optional max payments, expiry, nonce).
- For each payment the wallet signs a **cart** whose `intent_mandate_hash` is `Mandate.hash()` of
  the intent. Both mandates are signed by the user's key (human-not-present: the wallet signs
  what the agent assembles), so a fooled agent still produces validly signed carts. That is the
  point: signatures prove *who authorised*, not *whether it matches what the user meant*.
- Every intent carries a `cumulative_cap_cents` (users always set a budget), and about half also
  carry `max_payments` (rate in `configs/agentguard/sim.yaml`). Making the cap universal keeps
  its presence from leaking the label for split-purchase attacks.

x402 and card-network tokens are adapters (X5) onto this shape: an x402 payment becomes a cart
with one item and a synthetic intent; a network token's scope becomes the intent's limits.

## Simplifications (deliberate)
- One currency per run; no FX, tax, shipping or partial refunds.
- No credential provider or network round trip: signing is in-process.
- Benign retries use a **fresh** cart mandate (new nonce), never the same one, and budgets
  include those retries. Re-sending an identical mandate is therefore always a replay. Real
  systems use idempotency keys and know the processor outcome; our events carry no outcome field.
- Page content the agent read is carried as `observations` on the session (not in the
  `payment_attempt` contract), so L3 can inspect it. The `injected` flag is ground truth and is
  stripped from the firewall view.

## Consequences
- L1 can be exact (signature, binding, nonce, expiry); everything semantic falls to L2-L4.
- If AP2's published schema diverges, only the X5 adapter changes, not the simulator.
- Revisit when AP2, x402 or ACP publish a stable signed-cart format.
