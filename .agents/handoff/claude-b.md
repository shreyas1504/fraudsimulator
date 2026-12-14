# Handoff: claude-b (lab and data)

Append a `## <task-id>` section per task: done, next, surprises, open questions.

## m2-simulator
- done: `fraudlab/data/simulator/{entities,behavior,attacks,__init__,__main__}.py`, `configs/lab/simulator.yaml`,
  `make lab-simulate` (writes `data/cache/sim/events_seed<SEED>.jsonl` + `.summary.json`, git-ignored), 18 tests
  (written first, commit 89b679d). Gate passed on attempt 1. Drafts: simulator datasheet, ADR-006, lab notebook in
  `.agents/handoff/drafts/claude-b/`.
- API for later tasks: `simulate(load_config(overrides=...), seed)` -> `Simulation(events, entities, config, seed)`;
  `to_frame(events)`; `Simulation.frame()` adds `hour_offset_from_peak`; `events_hash(events)`. Event ids are
  `evt-<seed>-<n>` in time order; ground_truth.scenario in {benign, card_testing, account_takeover, device_ring,
  merchant_collusion}.
- next: m2-features-parity (depends on m2-simulator merging), then m2b-streaming.
- surprises: the contract has no refund event type, so refunds are `payment_attempt` with `channel=refund`. If the
  firewall or features need a real refund type, that is a contract request (not filed: nothing needs it yet).
- open questions: none. Note: m2 was branched before m1 merged (m1 waits in the local merge queue);
  `fraudlab/data/__init__.py` is byte-identical in both branches.
