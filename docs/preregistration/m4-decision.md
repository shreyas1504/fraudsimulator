# Pre-registration: m4-decision

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
Does a calibrated three-way policy (approve, step up, decline by expected cost) cost less than the best single probability threshold, and which calibrator is better?

## Hypothesis
Isotonic calibration beats Platt scaling on Brier score when the calibration set is large (the simulator), the three-way policy has lower expected cost than the best single threshold across the default cost settings, and the saving shrinks as the step-up catch rate s falls or the friction cost c_f rises.

## Metrics
- **Brier score** and **reliability error** (expected calibration error with 10 equal-mass bins) of raw, Platt and isotonic scores on the test split.
- **Expected cost per 10,000 transactions** of: the best single threshold (chosen on validation), the three-way policy (cost parameters `c_r`, `c_f`, `c_d`, `s` from `configs/lab/costs.yaml`).
- **Saving** = cost(best single threshold) - cost(three-way), with a 95% paired bootstrap CI (1,000 resamples of test rows).
- Sensitivity: saving over a grid of c_f (5 values) and s (5 values); the Pareto curve of cost against step-up volume.

## Success threshold
All fixed now:
1. The chosen calibrator has reliability error <= 0.02 on the test split.
2. The three-way policy is never worse than the best single threshold on validation (by construction of the search) and its saving on test is positive with the 95% CI lower bound above 0 at the default costs.
3. Property tests: each action's expected cost behaves correctly as fraud probability rises, and the policy picks the lowest-cost action.
4. The sensitivity heatmap reports every cell; cells where the saving CI includes 0 are marked, not hidden.
The 0.02 bound is a stated prior.

## Data and split
Simulator (always) and ULB/PaySim when present; time-ordered 60/20/20 as in M1 and M3. The model is the M3 leaderboard winner. Calibration is fitted on validation; the threshold and policy parameters are chosen on validation; the test split is touched once. Cost parameters are set in `configs/lab/costs.yaml` and committed before the run; they are never tuned to the result.

## Method
Train the winner, calibrate (Platt and isotonic), compare, implement `contracts.policy.DecisionPolicy`, search the best single threshold on validation, evaluate both policies on test with paired bootstrap, run the sensitivity grid, write `results/lab/m4_decision.json`.

## Baselines
Best single threshold; approve-all; decline-all-above-threshold without a step-up arm.

## What would count as a miss
- Reliability error above 0.02 after calibration: reported.
- Saving CI including 0 at the default costs: reported as no demonstrated benefit of the three-way policy for this data.
- X6 adopts the policy only if threshold 2 holds on the simulator.

## Limitations
Costs are assumptions, not measured business values; the step-up catch rate s is an assumption about human behaviour; simulator results do not transfer to real fraud rates.

## Result
pending
