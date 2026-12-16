# ADR-004: an amount-aware three-way expected-cost policy instead of a single threshold

- Status: accepted
- Date: 2026-12-16
- Task: m4-decision

## Context
A single probability threshold treats a small coffee purchase and a large cash-out the same way and has only two actions.
Payments and agent purchases have a third option: ask the customer to confirm (step-up), which costs a little friction
but stops most fraud. The policy must implement `contracts.policy.DecisionPolicy` so that the AgentGuard firewall can
adopt it (X6).

## Options considered
- The best single probability threshold, chosen on validation (approve or decline).
- An amount-aware two-way rule: decline when the expected fraud loss exceeds the false-decline cost.
- A three-way rule (approve, step up, decline) by lowest expected cost.

## Decision
`fraudlab/decision/policy.py` (`ThreeWayPolicy`) picks the action with the lowest expected cost given the calibrated
probability p, the amount A and the costs in `configs/lab/costs.yaml` (c_r, c_f, c_d, s):

- approve: `p * A`
- step up: `c_r + (1 - p) * c_f + p * (1 - s) * A`
- decline: `(1 - p) * c_d`

The deployed mode is chosen on validation as the cheaper of this rule and the best pair of probability cut-offs (a
search that contains the best single threshold), so it is never worse than one threshold on validation. Every decision
carries its expected costs and a reason trace.

## Why not the others
- Single threshold: ignores the amount, so it over-declines small payments and under-declines large ones; it was the
  most expensive policy on every dataset except approve-all.
- Two-way amount-aware rule: captures most of the saving, but the step-up arm still adds a measured saving on the
  simulator at a disclosed step-up volume.

## Evidence
- Simulator: against the best single threshold the three-way policy saves 4,433 USD per 10,000 payments, with a 95% CI
  from 2,059 to 7,499 (`results/lab/m4_decision.json#metrics.simulator_saving_per_10k`).
- The step-up arm over the amount-aware two-way rule adds 895 USD per 10k (CI 139 to 1,896) at 205 step-ups per 10k
  (`results/lab/m4_decision.json#metrics.simulator_saving_vs_two_way_expected_cost_per_10k`,
  `results/lab/m4_decision.json#metrics.simulator_step_ups_per_10k`).
- The saving's CI excludes 0 in all 25 cells of the c_f by s sensitivity grid (`results/lab/m4_decision.json`).
- On ULB the saving's CI includes 0 (`results/lab/m4_decision_real.json#metrics.ulb_saving_per_10k`): no demonstrated
  benefit there, as stated in `docs/preregistration/m4-decision.md`.

## Consequences
Decisions depend on the amount, so explanations show the amount next to the probability. The costs are assumptions; a
wrong c_f or s moves the step-up volume, so the friction budget (the PRD north star) must be re-checked after any cost
change. Calibration becomes load-bearing ([ADR-003](ADR-003-isotonic-vs-platt.md)). The scoring API serves this policy
(`api/app.py`).

## Revisit when
Revisit when measured business costs replace the assumed ones in `configs/lab/costs.yaml`, or if a dataset shows the
step-up arm costing more than it saves.
