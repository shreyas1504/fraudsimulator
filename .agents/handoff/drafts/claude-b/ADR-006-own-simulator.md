# ADR-006 (draft): build our own card simulator in addition to public datasets

Status: proposed (draft by claude-b for the integrator to finalize into docs/decisions/)
Task: m2-simulator

## Context
ULB (anonymised PCA features, two days) and PaySim (synthetic mobile money) are the standard public fraud
datasets. Neither has cards, devices, IPs or merchants as entities, nor attack-type labels, and ULB cannot be
redistributed. Launch 2 needs streaming events with entity keys (feature parity, Redis features, dedup by
card), and launch 3 needs per-scenario evaluation.

## Decision
Build a seeded simulator (`fraudlab/data/simulator/`) that emits the shared `payment_attempt` contract with
ground truth and a `scenario` tag, and keep ULB and PaySim as the external checks. Every result reports
`data_kind`, and simulator results are worded as relative comparisons.

## Consequences
- + Exact labels, entity keys, any volume, no licence or privacy issue, the same event schema as AgentGuard's
  agent sessions (one pipeline for both).
- + Scenario-level metrics (catch rate per attack) become possible.
- - Risk of "testing on our own assumptions": a detector may learn the simulator's stylised signatures.
  Mitigations: the datasheet lists every assumption, M3 ranks models on all three datasets and reports rank
  stability, and parameter sensitivity runs accompany simulator-only claims.

## Alternatives considered
- Public datasets only: no entities, no streaming story, ULB not redistributable.
- An existing open-source transaction generator: would still need the contract mapping and attack scenarios;
  owning the code keeps the seed and stream-independence guarantees testable.
