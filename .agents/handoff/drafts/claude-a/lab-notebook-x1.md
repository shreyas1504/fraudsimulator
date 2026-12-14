# Lab notebook: X1 agent commerce simulator (claude-a), 2026-12-14

- Wrote the acceptance tests first (31 in `tests/agentguard/x1_agent_sim`), including a
  *semantic* check per attack type, so a label like `prompt_injection` provably means "the
  agent bought something other than what the user described", not just "the generator said so".
- **Dead end caught by a test**: injection variant 1 added a catalog gift card. When the user's
  own intent was a gift-card purchase, the "derailed" cart could match the intent exactly, so the
  label was wrong. Fixed by giving the injected item a name that never appears in the catalog.
  Without the semantic test that would have shipped as label noise in the benchmark.
- **Label-leak hygiene**: attacks reuse the benign purchase planner, so an attacked session's
  intent is drawn from the same distribution as a benign one. Every intent has a cumulative cap.
  Benign sessions include the near misses the firewall must not punish: travel (the user's own
  new device, sometimes abroad), new devices, multi-payment intents, retries with fresh mandates,
  and pushy-but-harmless marketing copy on pages. IPs for users and attackers both come from the
  IPv6 documentation prefix, so the address format never identifies an attacker.
- **Per-event labels**: `agent_attack` events are the malicious part; `agent_attack_setup`
  events are legitimate steps an attack builds on (the victim's real payment before a replay,
  the first attempt before a runaway loop). X3 scores at session level per its pre-registration,
  so approving a setup event is correct behaviour, not a miss.
- **Throughput**: first measurement was below the 2,000 sessions per second bound under load
  from other workers on the same laptop. The profile showed Ed25519 signing dominating and
  repeated canonical-JSON hashing of the same mandates. Memoised mandate hashes in the builder.
  The bench test now takes the best of three batches in a fresh interpreter (no coverage
  tracing); the bound itself is unchanged.
- Variants 1 to 5 per attack type are distinct patterns (for example typosquat: substitution,
  suffix, transposition, homoglyph, dropped letter), selectable by id for X3's held-out split.
