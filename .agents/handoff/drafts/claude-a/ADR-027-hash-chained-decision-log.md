# ADR-027: Hash-chained decision log rather than plain logging

- Status: proposed (draft by claude-a, X2)
- Context task: x2-firewall

## Context
Every firewall decision (approve, step up, decline) must be auditable later: by the user
disputing a payment, by the operator investigating an incident, by a regulator. A plain log can
be edited, pruned or reordered without leaving a trace.

## Decision
- Entry n stores `prev` (the hash of entry n-1, 64 zeros for the first) and
  `hash = sha256(canonical_json({seq, prev, record}))`. `verify_chain` walks the chain and
  reports the first bad entry.
- The record holds the decision (action, probability, expected costs, reason trace, policy
  version) and the ids and hash of the mandates. Wall-clock latency is excluded, so the chain is
  reproducible run to run.
- A clean cut of the *tail* leaves a valid shorter chain, so the head hash must be anchored
  elsewhere (a receipt to the user, a periodic checkpoint) and passed as `expected_head`.
- In memory by default, optionally mirrored to a JSON Lines file.

## Consequences
- Any edit, deletion, insertion, reorder or middle truncation is detected (exact in the
  pre-registered tamper experiment); a plain append-only file detects none by construction.
- Cost is one sha256 over a small canonical JSON per decision, well inside the latency budget.
- Not a signature: whoever can rewrite the whole chain and every anchor can forge it. Signing
  checkpoints, or anchoring them externally, is the upgrade path (X6).
- Personal data in the log needs a retention policy; records hold ids and amounts, not names.
