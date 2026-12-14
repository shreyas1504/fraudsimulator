# ADR-027: Hash-chained decision log rather than plain logging

- Status: accepted
- Date: 2026-12-14
- Task: x2-firewall

## Context
Every firewall decision (approve, step up, decline) must be auditable later: by a user disputing a payment, by an
operator investigating an incident, by a regulator. A plain log can be edited, pruned or reordered without
leaving a trace.

## Options considered
- A plain append-only log file.
- A hash chain: each entry commits to the one before it.
- Signed entries with an external anchor (a transparency log).

## Decision
Entry n stores `prev` (the hash of entry n-1, zeros for the first) and `hash = sha256(canonical_json({seq, prev,
record}))`; `verify_chain` walks the chain and reports the first bad entry. The record holds the decision (action,
probability, expected costs, reason trace, policy version) and the ids and hash of the mandates. Wall-clock
latency is excluded so the chain is reproducible run to run. The head hash must be anchored elsewhere (a receipt to
the user, a periodic checkpoint) and passed as `expected_head`, because cutting the tail leaves a valid shorter
chain. In memory by default, optionally mirrored to a JSON Lines file.

## Why not the others
- A plain file detects nothing by construction.
- Signed, externally anchored entries are the upgrade path, but they need keys and a service, which the free
  constraint ([ADR-025](ADR-025-free-infrastructure-only.md)) rules out for now.

## Evidence
- Pre-registered tamper experiment: the chain detects every edit, deletion, insertion, reorder and middle
  truncation, the plain log none:
  [`results/agentguard/x2_latency.json#metrics.log_tamper_detection_rate`](../../results/agentguard/x2_latency.json)
  is 1.0000 and `metrics.plain_log_tamper_detection_rate` is 0.0000.
- Cost is inside the latency budget: `metrics.p99_latency_ms` in the same file includes logging.
- Reason traces are present on every decision: `metrics.reason_trace_coverage`.
- Pre-registration: [`docs/preregistration/x2-firewall.md`](../preregistration/x2-firewall.md).

## Consequences
- Tamper evidence for a few microseconds per decision.
- Not a signature: whoever can rewrite the whole chain and every anchor can forge it.
- Personal data in the log needs a retention policy; records hold ids and amounts, not names.

## Revisit when
Decisions must be non-repudiable to a third party, which calls for signed checkpoints or external anchoring (X6).
