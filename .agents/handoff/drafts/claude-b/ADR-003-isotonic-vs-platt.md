# ADR-003 (draft): how to choose between isotonic and Platt calibration

Status: proposed (claude-b, m4-decision). Evidence: `results/lab/m4_decision.json`.

## Context
The expected-cost policy multiplies probabilities by amounts, so it needs calibrated probabilities. The
pre-registered prior was that isotonic regression beats Platt scaling on large calibration sets. Isotonic is
non-parametric and fits any monotone distortion, but it overfits small sets and produces ties. Platt is a
two-parameter sigmoid on the logit: stable, but it can only fix one shape of distortion.

## Decision
- Fit both calibrators on the validation split.
- **Choose between them by cross-fitted Brier score inside validation (5 stratified folds).** Never choose on
  test, and never on the data the calibrator was fitted on (isotonic always wins in-sample).
- Always report raw, Platt and isotonic Brier score and equal-mass ECE on test.
- Accept the chosen calibrator only if its test ECE is at most 0.02.

## Evidence (simulator, M3 winner XGBoost)
Out-of-fold Brier in validation picked isotonic by a margin of 0.000013. On test, Platt had the lower Brier
(0.001523 against 0.001592), and the raw scores were already well calibrated (ECE 0.00018). All three are far
below the 0.02 bound, so the choice barely matters for this model. The prior "isotonic wins on large sets" was
not borne out.

## Consequences
- The choice is data-driven and auditable. It can switch to Platt on smaller data (ULB) without a code change.
- A boosted model trained without class re-weighting is close to calibrated already. Calibration is then a
  safety net, not a big correction. Models trained with `scale_pos_weight > 1` or balanced class weights would
  need it more.
- Isotonic creates flat steps, and so ties in probability. The policy's cut-offs and tie handling must cope
  with that; tests cover it.
