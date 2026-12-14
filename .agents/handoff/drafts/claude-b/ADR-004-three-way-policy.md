# ADR-004 (draft): an amount-aware three-way expected-cost policy instead of a single threshold

Status: proposed (claude-b, m4-decision). Evidence: `results/lab/m4_decision.json`.

## Context
A single probability threshold treats a $5 coffee and a $2,000 cash-out the same way and has only two actions.
Payments and agent purchases have a third option: ask the customer to confirm (step-up). That costs a little
friction but stops most fraud. The policy must implement `contracts.policy.DecisionPolicy`, so the AgentGuard
firewall can adopt it (X6).

## Decision
`fraudlab.decision.policy.ThreeWayPolicy` picks the action with the lowest expected cost, given the calibrated
probability p, the amount A and the costs (c_r, c_f, c_d, s):

- approve: `p * A`
- step up: `c_r + (1 - p) * c_f + p * (1 - s) * A`
- decline: `(1 - p) * c_d`

The deployed mode is chosen on validation, as the cheaper of this expected-cost rule and the best pair of
probability cut-offs (a search that contains the best single threshold). So the chosen policy is never worse
than one threshold on validation. Every decision carries its expected costs and a reason trace.

## Evidence (simulator)
- Against the best single threshold, the three-way policy saves 4,433 USD per 10,000 payments (95% CI 2,059 to
  7,499).
- An amount-aware approve/decline rule without step-up already captures most of that saving. The step-up arm
  adds 895 USD per 10k (CI 139 to 1,896) at 205 step-ups per 10k.
- The saving stays positive in all 25 cells of the c_f by s grid. It shrinks as the step-up catch rate s falls.

## Consequences
- Decisions depend on the amount, so explanations must show the amount next to the probability.
- The costs are assumptions in `configs/lab/costs.yaml`. A wrong c_f or s moves the step-up volume (the Pareto
  curve shows how much), so the friction budget (X3 north star) should be checked after any cost change.
- Calibration becomes load-bearing, because the rule multiplies probabilities by amounts. See ADR-003.
