# ADR-008: class-conditional split conformal for the false-alert budget, not a tuned threshold

- Status: accepted
- Date: 2026-12-16
- Task: m4-conformal

## Context
Operations wants a stated cap on how often legitimate customers are flagged ("at most alpha false alerts"). A threshold
tuned on validation data gives no stated guarantee and is easy to overfit.

## Options considered
- A threshold tuned on validation.
- The naive (1 - alpha) quantile of legitimate calibration scores, without the (n + 1) correction.
- Class-conditional split conformal: the ceil((n + 1)(1 - alpha))-th smallest legitimate calibration score.
- Mondrian (per-segment) conformal.

## Decision
Set the alert threshold by class-conditional split conformal prediction from legitimate calibration scores and alert
strictly above it (`fraudlab/models/conformal.py`). Fraud rows never touch the threshold.

## Why not the others
- Tuned threshold: no finite-sample guarantee, and the target and the evidence share data.
- Naive quantile: the same idea, slightly optimistic for small calibration sets. At the simulator's size the difference
  is negligible (mean false-alert rate 0.0499 for both at the middle alpha, `results/lab/m4_conformal.json`), but small
  sets (new merchants, segments) need the correction, so we keep it.
- Mondrian conformal: per-group guarantees need more data per group; future work.

## Evidence
- `results/lab/m4_conformal.json`: over 1,000 random splits the mean false-alert rate stays within its target at every
  alpha (`results/lab/m4_conformal.json#metrics.preregistered_criteria`), and the same holds on ULB and
  PaySim (`results/lab/m4_conformal_real.json`).
- The guarantee breaks under drift, as pre-registered: shifting legitimate scores by 2 calibration standard deviations
  takes the middle alpha to a false-alert rate of 0.4441 (the drift entry of
  `results/lab/m4_conformal.json#metrics.preregistered_criteria`).

## Consequences
A guarantee we can state, with its condition: exchangeability. It is marginal, not per subgroup, and it breaks under
drift, so in production the threshold must be recalibrated on recent legitimate traffic and the realised false-alert
rate monitored. In time order on the simulator (calibrate on the validation period, test on the later period) the rate
overshoots modestly because of the simulator's built-in drift.

## Revisit when
Revisit when per-segment false-alert caps are required (Mondrian conformal), or when monitoring shows the realised
false-alert rate drifting above alpha between recalibrations.
