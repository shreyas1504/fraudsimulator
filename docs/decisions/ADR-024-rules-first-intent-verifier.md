# ADR-024: Rules-first intent verifier; an LLM only for ambiguous matches

- Status: accepted
- Date: 2026-12-14
- Task: x2-firewall

## Context
L3 has to answer "is this cart what the user asked for?" on every payment, inside the latency budget, with no API
key needed to run or reproduce, and deterministically enough to be pre-registered and tested.

## Options considered
- Rules first (structure and itemised-name checks), with an optional judge only for ambiguous cases.
- An LLM judge on every payment.
- Exact string matching of cart item names against the intent text.

## Decision
- Rules first: structural checks against the signed intent (allowlist, currency, per-payment ceiling, total equals
  items, categories), then item checks: every cart item must be a requested item, in at most the requested
  quantity, with names compared as normalised token sets.
- Three verdicts: match, mismatch, uncertain. Only uncertain (a free-text intent whose words do not cover the
  items) may reach an optional judge plug-in. It is absent by default; an LLM judge must ship with cached outputs
  so runs stay free and reproducible.
- Page content the agent read is scanned separately for instructions aimed at an agent. A hit is a soft signal,
  not a hard decline. Verdicts become probabilities so the cost policy, not L3, chooses the action.

## Why not the others
- An LLM on every payment costs money, adds latency and is not deterministic, so it cannot meet the free and
  pre-registered constraints.
- Exact matching is far too brittle: it flags almost every benign cart
  (`x2_latency.json#metrics.intent_false_mismatch_rate_exact_baseline`).

## Evidence
- Planted mismatches are caught in full:
  [`results/agentguard/x2_latency.json#metrics.intent_catch_rate_planted`](../../results/agentguard/x2_latency.json)
  is 1.0000.
- The pre-registered false-mismatch bound was missed on the frozen benign fixture:
  `metrics.intent_false_mismatch_rate` is 0.0922 against a pre-registered bound of one percent (`metrics.preregistered_thresholds_met`
  has `intent_false_mismatch` false). This is recorded, not hidden.
- The fix attempt on a new, separately frozen fixture reduced it but still missed the bound:
  [`results/agentguard/x2b_intent_v2.json#metrics.intent_false_mismatch_rate_v2`](../../results/agentguard/x2b_intent_v2.json)
  is 0.0280, against 0.0390 for the old normaliser on the same fixture, with the planted catch rate still
  1.0000.
- Pre-registrations: [x2-firewall](../preregistration/x2-firewall.md) and
  [x2b-intent-v2](../preregistration/x2b-intent-v2.md).

## Consequences
- Fast and exact on itemised intents, brittle on item names it was not designed for. The remaining false
  mismatches are listed by category in `x2b_intent_v2.json#metrics.failing_categories_v2`.
- Free-text intents route to uncertain (a step-up at typical amounts) unless a judge is configured: friction
  instead of silent approval.
- Every improvement must be measured on a new, separately frozen fixture.

## Revisit when
A cached, reproducible judge is available and a pre-registered run shows it lowers the false-mismatch rate
below the bound without losing planted catches.
