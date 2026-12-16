# Pre-registration: m4-conformal

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
Does class-conditional split conformal prediction on legitimate calibration scores keep the false-alert rate at or below its target alpha, and does the guarantee visibly fail under drift?

## Hypothesis
Over many random calibration/test splits the false-alert rate on legitimate transactions is at most alpha plus Monte Carlo error; when the legitimate score distribution shifts after calibration the rate exceeds alpha by a clear margin.

## Metrics
- For alpha in {0.01, 0.05, 0.10}: the **empirical false-alert rate** on held-out legitimate test rows for each of 1,000 random splits; report the mean, the standard error across splits and the 95th percentile.
- The threshold is the ceil((n+1)(1-alpha))-th order statistic of the legitimate calibration scores.
- **Drift**: shift the legitimate test scores by delta in {0.5, 1.0, 2.0} calibration standard deviations (on the logit scale); report the false-alert rate at each delta.

## Success threshold
All fixed now:
1. For each alpha, the mean empirical false-alert rate over the 1,000 splits is at most alpha + 2 standard errors.
2. For each alpha, at least 90% of individual splits have a false-alert rate within alpha plus 3 binomial standard deviations of the test size.
3. Under drift at delta = 2.0 the false-alert rate is at least 2 times alpha for alpha = 0.05 (the demonstration that the guarantee breaks). This is recorded as a result, and a smaller effect would be reported as a miss of the demonstration.
The multipliers are stated priors (standard Monte Carlo tolerances).

## Data and split
Scores from the M3 winner on the simulator (always) and ULB/PaySim when present. Legitimate rows of the validation-plus-test period are pooled and randomly split 50/50 into calibration and test, 1,000 times (seeds 3000 to 3999); fraud rows are not used for the threshold (class-conditional). Time-ordered splitting is the drift demo's job, not the coverage experiment's.

## Method
Implement the conformal threshold, run the 1,000 splits per alpha, aggregate, run the drift demonstration, write `results/lab/m4_conformal.json` with the exchangeability caveat stated.

## Baselines
A fixed score threshold set to the empirical (1-alpha) quantile on the full legitimate set (no split) and a naive quantile of the calibration set without the (n+1) correction.

## What would count as a miss
- Mean false-alert rate above alpha + 2 standard errors: reported with the split sizes (this would indicate an implementation error first).
- Drift effect below 2 times alpha: the demonstration is reported as not achieved at those settings.

## Limitations
The guarantee needs exchangeability between calibration and test rows; real transaction streams are not exchangeable over time, which is exactly what the drift demonstration shows. The guarantee is marginal, not conditional on any subgroup.

## Result
Measured by `experiments/m04_conformal.py` (1,000 splits, seeds 3000 to 3999). Simulator:
`results/lab/m4_conformal.json`. ULB and PaySim: `results/lab/m4_conformal_real.json`.

| # | Criterion | Simulator | ULB | PaySim |
| --- | --- | --- | --- | --- |
| 1 | Mean false-alert rate <= alpha + 2 SE, each alpha | met: 0.0100 / 0.0499 / 0.1000 at alpha 0.01 / 0.05 / 0.10 | met | met |
| 2 | >= 90% of splits within alpha + 3 binomial SD, each alpha | met | met | met |
| 3 | At delta = 2.0 the rate is >= 2x alpha for alpha = 0.05 | met: 0.4441 (8.9x) | met: 0.6044 (12.1x) | met: 1.0000 (20x) |

Overall: met. The conformal threshold holds its false-alert budget on all three datasets, and a 2-standard-deviation
shift of legitimate scores breaks it by a wide margin, as pre-registered. In time order on the simulator (calibrate on
the validation period, test later) the rate at alpha 0.05 was 0.0539, a modest overshoot from the simulator's drift.
