# ADR-003: choose between isotonic and Platt calibration by cross-fitted Brier score

- Status: accepted
- Date: 2026-12-16
- Task: m4-decision

## Context
The expected-cost policy ([ADR-004](ADR-004-three-way-policy.md)) multiplies probabilities by amounts, so it needs
calibrated probabilities. The pre-registered prior (`docs/preregistration/m4-decision.md`) was that isotonic regression
beats Platt scaling when the calibration set is large. Isotonic is non-parametric and fits any monotone distortion, but
it overfits small sets and produces ties; Platt is a two-parameter sigmoid on the logit, stable but limited to one shape
of distortion.

## Options considered
- Always isotonic (the pre-registered prior for large sets).
- Always Platt.
- Fit both on validation and choose by cross-fitted Brier score inside validation.

## Decision
Fit both calibrators on the validation split and choose between them by out-of-fold Brier score from 5 stratified folds
inside validation. Never choose on test, and never on the rows a calibrator was fitted on (isotonic always wins
in-sample). Always report raw, Platt and isotonic Brier score and equal-mass ECE on test, and accept the chosen
calibrator only if its test ECE is within the pre-registered bound.

## Why not the others
- Always isotonic: the prior was not borne out. On the simulator test split Platt had the lower Brier score, and on ULB
  (few positives) isotonic would be the riskier choice.
- Always Platt: it cannot fix a non-sigmoid distortion, which models trained with class re-weighting produce.

## Evidence
- Simulator, M3 winner XGBoost (`results/lab/m4_decision.json`): validation chose isotonic; on test, Platt Brier
  0.0015 against isotonic 0.0016 (`results/lab/m4_decision.json#metrics.simulator_platt_brier`,
  `results/lab/m4_decision.json#metrics.simulator_isotonic_brier`). The raw scores were already well calibrated
  (`results/lab/m4_decision.json#metrics.simulator_raw_ece`).
- ULB chose Platt with the same code (`results/lab/m4_decision_real.json#metrics.ulb_chosen_calibrator`); PaySim chose
  isotonic (`results/lab/m4_decision_real.json#metrics.paysim_chosen_calibrator`).
- Every chosen calibrator met the reliability bound: `docs/preregistration/m4-decision.md` (Result).

## Consequences
The choice is data-driven and auditable and switches per dataset without a code change. A boosted model trained without
class re-weighting is close to calibrated already, so calibration is a safety net rather than a big correction here.
Isotonic creates flat steps and therefore ties in probability; the policy's cut-offs and tie handling must cope, and
tests in `tests/fraudlab/m4_decision/test_costs_and_policy.py` cover it.

## Revisit when
Revisit if a model is trained with class re-weighting or a calibration set falls to a few hundred positives, where the
cross-fitted choice becomes noisy and a fixed rule (Platt) may be safer.
