# Handoff: claude-a (product engine)

Append a `## <task-id>` section per task: done, next, surprises, open questions.

## x1-agent-sim
- done: `agentguard/mandate_keys.py` (Ed25519 via `cryptography`, sign/verify over contract
  signing bytes, never raises on garbage); `agentguard/sim/` (world, session builder, benign
  sessions, `attacks/` with 7 types x 5 variants); `configs/agentguard/sim.yaml` (all rates,
  amounts, `.example` merchant catalog); `experiments/x1_sim_sample.py` + `make product-sim`
  writing `results/agentguard/x1_sim_sample.jsonl` (100 sessions, seed from config). 31 task
  tests, gate green on first attempt.
- API for X2/X3: `Simulator(config, seed).generate(n, attack_type=None, variants=None,
  benign_only=False)` -> `Session` (intent, submissions[(cart, event)], events, observations,
  user_public_key, attack_type, variant). `Submission.observed_event()` and
  `Session.to_dict(include_ground_truth=False)` are the firewall's view. `sim.key_registry`
  maps key_id -> public key. Stream is stateful: X3 should use separate Simulator seeds per split.
- surprises: (1) the semantic attack tests caught a label bug (injected gift card colliding
  with a gift-card intent); (2) Ed25519 signing dominates generation time and the laptop is
  shared with other workers, so the bench takes the best of 3 batches (bound unchanged).
- modelling choices worth a look (ADR-022): both mandates are user-signed (wallet signs what the
  agent assembles); benign retries use fresh mandates, so re-sending the same mandate is always
  replay; budgets cover benign retries; every intent has a cumulative cap (avoids a label leak).
- next: tag the merge commit `x1-frozen` once merged (X3 pre-registration), then x2-firewall.
- open questions: none blocking. ADR-022/023 drafts and notebook in
  `.agents/handoff/drafts/claude-a/`.

## x2-firewall (BLOCKED)
- reason: needs integrator: REQ-2 (determinism hash must ignore volatile latency metrics; verified two runs are hash-identical once volatile values are dropped) and REQ-3 (card test 3 asserts the false-mismatch bound the pre-registration says to record as a miss; measured miss is in results/agentguard/x2_latency.json; not retuned, fixtures not regenerated). Everything else green: ownership, 52/53 task tests, lint, readme --require, reproduce x2, results envelope.
- work in progress is on branch `agent/claude-a/x2-firewall` (gate attempts: 1)
- next: take the next unblocked task
