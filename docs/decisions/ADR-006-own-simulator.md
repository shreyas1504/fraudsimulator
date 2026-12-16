# ADR-006: build our own card simulator in addition to the public datasets

- Status: accepted
- Date: 2026-12-16
- Task: m2-simulator

## Context
ULB (anonymised PCA features over two days) and PaySim (synthetic mobile money) are the standard public fraud datasets.
Neither has cards, devices, IPs or merchants as entities, nor attack-type labels, and ULB cannot be redistributed.
Launch 2 needed streaming events with entity keys (feature parity, Redis features, dedup by card), and launch 3 needs
per-scenario evaluation.

## Options considered
- Public datasets only.
- An existing open-source transaction generator, mapped to our contract.
- A seeded simulator of our own that emits the shared `payment_attempt` contract, with the public datasets kept as
  external checks.

## Decision
Build a seeded simulator (`fraudlab/data/simulator/__init__.py`) that emits `payment_attempt` events with ground truth
and a `scenario` tag, and keep ULB and PaySim as the external checks. Every result reports `data_kind`, and simulator
results are worded as relative comparisons.

## Why not the others
- Public datasets only: no entities, no streaming story, and ULB cannot be shipped with the repository.
- An existing generator: it would still need the contract mapping and the attack scenarios, and owning the code keeps
  the seed and stream-independence guarantees testable.

## Evidence
- The simulator feeds the online/offline feature parity check with entity keys (`results/lab/m2_parity.json`).
- M3 ranks the same models on the simulator, ULB and PaySim side by side (`results/lab/m3_leaderboard_real.json`), which
  is how simulator-only conclusions are checked.

## Consequences
Exact labels, entity keys, any volume, no licence or privacy issue, and the same event schema as AgentGuard's agent
sessions (one pipeline for both). The risk is testing on our own assumptions: a detector may learn the simulator's
stylised signatures. Mitigations: the datasheet lists every assumption, M3 reports rankings on all three datasets with
rank stability, and simulator-only claims come with sensitivity runs.

## Revisit when
Revisit if a public dataset with entity keys and attack labels becomes available under a licence that allows
redistribution, or if simulator and real-data rankings disagree on a claim the project makes.
