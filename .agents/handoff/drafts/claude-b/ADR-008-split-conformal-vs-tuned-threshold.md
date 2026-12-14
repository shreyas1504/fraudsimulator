# ADR-008: class-conditional split conformal for the false-alert budget, not a tuned threshold (draft, claude-b)

Status: proposed (draft for cursor's ADR pass)
Task: m4-conformal

## Context
Operations wants a stated cap on how often legitimate customers are flagged ("at most 5% false
alerts"). A threshold tuned on validation data gives no stated guarantee and is easy to overfit.

## Decision
Set the alert threshold by class-conditional split conformal prediction: from n legitimate
calibration scores take the ceil((n+1)(1-alpha))-th smallest, and alert strictly above it
(`fraudlab/models/conformal.py`). Fraud rows never touch the threshold.

## Alternatives
- **Tuned threshold on validation**: no finite-sample guarantee; the target and the evidence share data.
- **Naive (1-alpha) quantile without the (n+1) correction**: same idea, slightly optimistic at small n.
  At the simulator's size (about 41,000 calibration rows) the difference is negligible: mean
  false-alert rates 0.04993 (conformal) vs 0.04996 (naive) at alpha 0.05 (`results/lab/m4_conformal.json`).
  The correction matters for small calibration sets (new merchants, segments), which is why we keep it.
- **Mondrian / per-segment conformal**: conditional guarantees per group; more data per group needed. Future work.

## Consequences
- A guarantee we can state, with its condition: exchangeability. It is marginal, not per subgroup.
- It breaks under drift, and the experiment shows how badly: a 2-sd logit shift of legitimate scores
  takes alpha 0.05 to a 0.444 false-alert rate (8.9x). In production the threshold must be
  recalibrated on recent legitimate traffic and the realised false-alert rate monitored.
- In time order on the simulator (calibrate on the validation period, test on the later period)
  the rate at alpha 0.05 was 0.054: a modest overshoot from the simulator's built-in drift.
