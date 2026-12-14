# ADR-024: Rules-first intent verifier; an LLM only for ambiguous matches

- Status: proposed (draft by claude-a, X2)
- Context task: x2-firewall

## Context
L3 has to answer "is this cart what the user asked for?" on every payment, inside the latency
budget, with no API key required to run or reproduce, and deterministically enough to be
pre-registered and tested.

## Decision
- **Rules first.** Structural checks against the signed intent (allowlist, currency, per-payment
  ceiling, total equals items, categories), then item checks: the description's
  "<qty> x <name>" entries are parsed and every cart item must be a requested item in at most
  the requested quantity. Names are compared as normalised token sets (lowercase, parentheticals
  dropped, filler words dropped, light stemming), so case, plurals, hyphens and pack-size notes
  do not count as a change.
- **Three verdicts**: MATCH, MISMATCH, UNCERTAIN. Only UNCERTAIN (a free-text intent whose words
  do not cover the items) may reach an optional judge plug-in: any object with
  `judge(intent, cart) -> (verdict, score, rationale)`. It is absent by default; an LLM judge
  must ship with cached outputs so runs stay free and reproducible.
- **Untrusted content is scanned separately**: page text the agent read is checked for
  instructions aimed at an agent (override phrases, role prefixes, HTML comments, zero-width
  characters, "do not ask for confirmation"). Marketing copy does not trip it. A hit is a soft
  signal, not a hard decline.
- Verdicts become probabilities (`l3.*_probability` in the policy) so the cost policy, not L3,
  chooses the action.

## Consequences
- Fast and exact on itemised intents: the planted-mismatch set was caught in full (see
  results/agentguard/x2_latency.json).
- Brittle on names it was not designed for. The pre-registered false-mismatch bound was missed
  on the frozen benign fixture; the causes (filler words checked before stemming, plurals of
  short tokens, and fixture-generator artifacts) are documented in REQ-3. Improvements must be
  measured on a new, separately frozen fixture.
- Free-text intents are routed to UNCERTAIN (a step-up at typical amounts) unless a judge is
  configured: friction instead of silent approval.
