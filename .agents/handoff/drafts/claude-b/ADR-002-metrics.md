# ADR-002 (draft): PR-AUC, recall at fixed FPR and $ cost instead of accuracy or ROC-AUC

Status: proposed (draft by claude-b for the integrator to finalize into docs/decisions/)
Task: m1-leaky-vs-honest

## Context
With a fraud prior near 0.17% (ULB: 492 of 284,807 rows), a model that predicts "legit" for every
row has accuracy above 99.8%, and ROC-AUC rewards ranking among the huge negative class that no
analyst will ever review. The legacy app reported a confusion matrix at a fixed 0.5 threshold
on all rows, including training rows.

## Decision
- Headline ranking metric: PR-AUC (average precision, `sklearn.metrics.average_precision_score`),
  always with a 95% percentile bootstrap CI (stratified by class, 1,000 resamples,
  `fraudlab/eval/bootstrap.py`), always on held-out, time-ordered test rows.
- Operating-point metrics: recall at a fixed false-positive rate (alert budget) and expected $
  cost per transaction (M4), at thresholds chosen on validation, never on test.
- Always report the trivial floor (prior-rate scorer; its PR-AUC equals the test fraud rate)
  next to any PR-AUC so readers can see the scale.
- Accuracy and ROC-AUC may appear in appendices, never as headlines.

## Evidence
`results/lab/m1_leaky_vs_honest.json`: `trivial_prior_pr_auc` (the floor) next to
`honest_pr_auc` and `leaky_pr_auc`. The threshold step of the ablation
(`metrics.ablation.value[3]`) also shows why PR-AUC alone is not enough: moving the threshold
choice from test to validation barely changes PR-AUC (it is threshold-free) but changes recall
and precision at the threshold (`recall_after`, `precision_after`) a lot.

## Consequences
- Numbers look worse than accuracy-based reports; that is the point.
- Every result needs a CI, which costs runtime; the fast weighted AP in `bootstrap.py` keeps
  1,000 resamples of 285k rows to seconds.
