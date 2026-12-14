# Lab notebook: m2b-agent-routing (draft)

No results file for this task; numbers are from a local run, not for the README.

## Built
- `pipeline/agents.py`: X1 sessions (agentguard.sim, used as-is) -> payment_attempt dicts with ground
  truth; `each_attack` guarantees every attack type; sessions spread over a period (seeded start
  times, each session's own step gaps kept, steps past the end dropped).
- One stream for both: Kafka key = card, else agent session (`streaming.schemas.message_key`), so a
  session's steps share a partition. Contract: `amount_positive` allows 0 for agent browse steps;
  `mcc_format` applies to card events (agent merchants carry category names).
- Silver: `entity_id` (card, or `user:<customer>`), agent context columns, `attack_type`, `variant`.
  Gold features keyed by `entity_id` (card features unchanged, tested against `offline_features`);
  gold_labels / model_inputs carry `source`, scenario, attack_type, variant. dbt tests: card_id not
  null on card rows, session_id on agent rows, agent_action and attack_type accepted values,
  variant 1..5, amount >= 1 except browse (43 tests).
- Checks: null rate per source (conditional columns), amount range allows browse = 0.
- Online feature consumer skips events without a card (`stats["not_card"]`); offline gold covers them.
- Daily pipeline: `LabResource.agent_sessions` / `--agents`; scores carry `source`.

## Local run: `python -m pipeline.lakehouse --memory --agents 3000` (seed 42)
card 140,094 events (1,616 fraud); agent 18,944 events (6,185 fraud, all 7 attack types);
0 contract-quarantined, 0 too late, 43 dbt tests and 5 checks pass.

## Surprises
- X1 starts a session every ~4 s; mixed in raw, 3,000 sessions piled into the first hours of day 1
  and the row-count check (correctly) warned. Sessions are now spread over the period.
- Injected late delivery puts some of a session's steps out of order; the per-partition watermark
  classes each such step late (tested).
