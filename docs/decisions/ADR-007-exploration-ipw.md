# ADR-007: random exploration plus IPW to measure fraud when labels come from our own alerts

- Status: accepted
- Date: 2026-12-16
- Task: m5-selection-bias

## Context
A deployed fraud model decides which payments analysts review. Only reviewed payments get a confirmed label; missed
fraud shows up later, and only partly, as chargebacks. So labelled data underestimates fraud and overstates the model's
recall, and every refit learns from the model's own blind spots. The lab (M5) and the firewall's north star both need
fraud-rate and catch-rate estimates that do not inherit this bias.

## Options considered
- Naive estimates from review labels, optionally plus chargebacks.
- Doubly robust estimation (an outcome model plus an IPW correction).
- A small uniform random exploration arm plus inverse-propensity weighting (Horvitz-Thompson, with self-normalised and
  clipped variants reported).

## Decision
Review each unflagged payment with a known probability e (1 in 100 by default) in addition to the model's top alerts,
log the propensity with every review decision, and estimate fraud rate and recall by IPW (`fraudlab/bias/ipw.py`).
Report the naive estimates next to them as the baseline the bias is measured against. An estimate without a known
propensity is not reported as unbiased.

## Why not the others
- Naive plus chargebacks: biased downward by the share of missed fraud that never charges back, which is unknown in
  practice.
- Doubly robust: lower variance when the outcome model is good, but adds a second model to validate; with designed,
  non-extreme propensities plain IPW is already unbiased.

## Evidence
- `results/lab/m5_selection_bias.json`: the naive fraud-rate estimate is biased down by more than the pre-registered
  margin (`results/lab/m5_selection_bias.json#metrics.default_fraud_rate_naive_rel_bias`), while IPW's bias is small
  (`results/lab/m5_selection_bias.json#metrics.default_fraud_rate_ipw_rel_bias`).
- IPW's interval coverage fell short of the pre-registered target
  (`results/lab/m5_selection_bias.json#metrics.default_fraud_rate_ipw_coverage`), a stated miss in
  `docs/preregistration/m5-selection-bias.md`: the point estimate is unbiased, its bootstrap interval is too narrow.
- The variance cost is disclosed, not thresholded
  (`results/lab/m5_selection_bias.json#metrics.default_fraud_rate_ipw_variance_ratio`).

## Consequences
Exploration costs reviewer time on random traffic, and a small arm finds few frauds, so IPW intervals are wide; the
variance ratio is the disclosed price of an unbiased estimate. Under uniform exploration the weights take only two
values, so clipping changes nothing (M5 reports it to show this). Selection bias in the training labels is a separate
problem; weighting the training loss by the inverse propensity is the natural next step and is not covered here.

## Revisit when
Revisit if exploration must drop well below the default rate, if propensities become estimated rather than designed
(then doubly robust estimation earns its complexity), or once a better interval method fixes the coverage shortfall.
