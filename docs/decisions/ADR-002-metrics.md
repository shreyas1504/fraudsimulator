# ADR-002: PR-AUC, recall at a fixed false-positive rate and cost, not accuracy or ROC-AUC

- Status: accepted
- Date: 2026-12-14
- Task: m1-leaky-vs-honest

## Context
With 492 frauds in 284,807 rows, a model that predicts "legit" for every row has near-perfect accuracy, and
ROC-AUC rewards ranking among the huge negative class that no analyst will ever review. The legacy app reported
a confusion matrix at a fixed 0.5 threshold on all rows, including training rows.

## Options considered
- Accuracy and a confusion matrix at 0.5.
- ROC-AUC.
- PR-AUC (average precision) as the ranking metric, with recall at a fixed false-positive rate and expected
  dollar cost as operating-point metrics.

## Decision
- Headline ranking metric: PR-AUC, always with a 95% percentile bootstrap interval (stratified by class,
  `fraudlab/eval/bootstrap.py`), always on held-out, time-ordered test rows.
- Operating-point metrics: recall at a fixed false-positive rate (the alert budget) and expected cost per
  transaction (M4), at thresholds chosen on validation, never on test.
- Always report the trivial floor (the prior-rate scorer, whose PR-AUC equals the test fraud rate) next to any
  PR-AUC.
- Accuracy and ROC-AUC may appear in appendices, never as headlines.

## Why not the others
- Accuracy is maximised by approving everything at this prior.
- ROC-AUC hides poor precision when negatives dominate.

## Evidence
- The floor next to the scores: `results/lab/m1_leaky_vs_honest.json#metrics.trivial_prior_pr_auc`,
  [`metrics.honest_pr_auc`](../../results/lab/m1_leaky_vs_honest.json) and `metrics.leaky_pr_auc`.
- The threshold step of the ablation (`metrics.ablation.value[3]`) shows why PR-AUC alone is not enough: moving
  the threshold choice from test to validation barely changes PR-AUC (it is threshold-free) but changes recall
  and precision at the threshold.
- Pre-registration: [`docs/preregistration/m1-leaky-vs-honest.md`](../preregistration/m1-leaky-vs-honest.md).

## Consequences
- Numbers look worse than accuracy-based reports; that is the point.
- Every result needs an interval, which costs runtime; the fast weighted average precision in `bootstrap.py`
  keeps a thousand resamples of 285,000 rows to seconds.

## Revisit when
A decision depends on a calibrated probability rather than a ranking (M4 adds calibration and cost), or a metric
with a better small-prior behaviour is accepted in the fraud literature.
