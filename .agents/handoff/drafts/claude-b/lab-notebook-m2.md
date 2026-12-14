# Lab notebook entry (draft for docs/lab-notebook.md): M2 card simulator, 2026-12-14

- Built the simulator in three modules (entities, behaviour, attacks) with one random stream per component,
  spawned in a fixed order from the master seed. Test: resizing card testing leaves every benign event
  identical.
- Tolerance tests compare the simulated fraud rate, per-scenario counts, arrival rate and per-MCC log-amount
  median and spread against values implied by the config; the shipped default config is held to the same
  tolerances (test `test_shipped_default_config_meets_its_own_tolerances`).
- Design choice: refunds are `payment_attempt` events with `channel=refund` (the contract has no refund type);
  flagged in the datasheet. If downstream needs a distinct event type, that is a contract request.
- Dead end: my first small test fixture used attack counts sized for the full population, which would have put
  fraud near 7% of events, outside the configured band; scaled the fixture to the small population before the
  first run.
- Branching note: m2 was branched from main before m1 merged; `fraudlab/data/__init__.py` is byte-identical in
  both branches so the merge is clean.
