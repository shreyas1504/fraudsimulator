# Pre-registration: m5-selection-bias

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
When only reviewed alerts get labels, how biased is the naive fraud-rate and recall estimate, and does inverse-propensity weighting (IPW) with 1% random exploration remove the bias at an acceptable variance cost?

## Hypothesis
The naive estimate (labels from reviewed alerts plus chargebacks) is biased downward because unreviewed fraud surfaces only partly; IPW with random exploration is unbiased within its CI; clipping and self-normalisation trade a little bias for lower variance.

## Metrics
- **Relative bias** of each estimator of the true fraud rate and of the true recall of the flagging model: (estimate - truth) / truth, averaged over 200 independent repetitions of the whole simulation (seeds 1000 to 1199).
- **95% CI coverage**: fraction of the 200 repetitions whose estimator 95% bootstrap interval (500 resamples) contains the truth.
- **Variance ratio**: variance of the estimator across repetitions divided by that of the naive estimator.
- Estimators: naive; naive plus chargebacks; IPW; IPW clipped (weights capped at the 99th percentile); self-normalised IPW.

## Success threshold
All fixed now:
1. Naive relative bias of the fraud-rate estimate is below -0.20 (at least 20% under-estimate) at the default settings, showing the problem exists in the simulation.
2. IPW (unclipped) absolute relative bias <= 0.05 and CI coverage >= 0.90 over the 200 repetitions.
3. The variance ratio of every IPW variant is reported with its CI; no threshold is placed on it (it is a cost to be disclosed).
4. Clipped and self-normalised IPW each report bias and variance next to unclipped IPW.
The 0.20 and 0.05 values are stated priors.

## Data and split
Simulated only (the lab simulator with known ground truth). 10 rounds; each round the legacy model flags the top 1% of events by score; analysts review all flagged events; the exploration arm reviews a further 1% sampled uniformly at random (propensity known); unreviewed fraud later appears as a chargeback with probability q = 0.30 (sensitivity at 0.10 and 0.60). Model refits each round on the labels available at that time. There is no train/test split in the usual sense; each repetition is a fresh simulation seed.

## Method
Simulate the rounds with known propensities, compute each estimator against ground truth, repeat 200 times, aggregate bias, coverage and variance, run the sensitivity over q and the exploration rate, write `results/lab/m5_selection_bias.json`.

## Baselines
The naive estimator is the baseline; an oracle that sees all labels gives the reference.

## What would count as a miss
- IPW bias above 0.05 or coverage below 0.90: reported, with the cause (for example extreme weights).
- Naive bias above -0.20 in magnitude not reached: the problem is smaller than claimed in this simulation; reported.
- Any estimator that uses ground-truth labels of unreviewed events is a bug and voids the run.

## Limitations
A simulation with known propensities: real propensities are estimated, not known, which adds error not measured here. One flagging model and one chargeback-delay model are used. Exploration at 1% costs reviewer time that is not priced here.

## Result
Measured by `experiments/m05_selection_bias.py` (200 repetitions, seeds 1000 to 1199):
`results/lab/m5_selection_bias.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Naive fraud-rate relative bias below -0.20 | -0.3856 (naive plus chargebacks -0.2700) | met |
| 2 | IPW absolute relative bias <= 0.05 and CI coverage >= 0.90 | fraud rate: bias -0.0127, coverage 0.885; recall: bias +0.0455, coverage 0.885 | **missed** (coverage) |
| 3 | Variance ratio of every IPW variant reported with its CI | IPW fraud rate 37.81 (CI 29.39 to 48.75); recall 1,615 | met |
| 4 | Clipped and self-normalised IPW reported next to IPW | clipped identical to IPW (two weight values); self-normalised bias -0.0131 | met |

Overall: partly met. The problem exists as claimed (the naive estimate misses 39% of fraud) and IPW removes the bias in
the point estimate, but its 500-resample bootstrap interval covers the truth in 88.5% of repetitions rather than the
pre-registered 90%: the intervals are slightly too narrow for an estimator driven by a handful of explored frauds per
run. No estimator used ground-truth labels of unreviewed events.
