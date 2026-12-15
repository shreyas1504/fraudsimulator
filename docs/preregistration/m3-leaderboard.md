# Pre-registration: m3-leaderboard

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
Which detector family ranks first on fraud PR-AUC, recall at 1% false-positive rate and expected dollar cost, and is the ranking stable?

## Hypothesis
Gradient-boosted trees (XGBoost, LightGBM) rank above logistic regression and random forest on PR-AUC on every dataset that is present, and the unsupervised Isolation Forest ranks last. The rank order is stable under resampling.

## Metrics
- **PR-AUC** (average precision), **recall at 1% FPR** (the threshold at which 1% of legitimate test rows are flagged) and **expected $ cost** per 10,000 transactions under `configs/lab/costs.yaml` (review cost, friction cost, false-decline cost, fraud loss = transaction amount), all on the held-out test split.
- 95% CI: percentile bootstrap, 1,000 resamples of test rows (stratified by class), seed 42.
- Pairwise difference in PR-AUC between models: paired bootstrap on the same resampled rows; p-values Holm-corrected across all pairs of one dataset.
- **Rank stability**: Kendall's tau between the model ranking on the full test split and the ranking on each of 200 bootstrap resamples; report the mean and the 5th percentile.

## Success threshold
All fixed now, per dataset that is present (the simulator always; ULB and PaySim when the files are present):
1. Every model passes `contracts.detector.check_detector_contract`.
2. The best of XGBoost and LightGBM beats logistic regression by at least 0.02 PR-AUC with a Holm-adjusted p < 0.05.
3. Mean Kendall's tau across bootstrap resamples >= 0.70.
4. Isolation Forest has the lowest PR-AUC of the five models.
5. The bootstrap CI helper recovers a known synthetic answer (95% interval covers the true value in at least 93 of 100 trials) and the Holm correction equals a hand-computed example.
Thresholds 2 to 4 are priors from published tabular-fraud benchmarks, not tuned on any run.

## Data and split
Time-ordered 60% train, 20% validation, 20% test on ULB (`Time`), PaySim (`step`) and the simulator (event time); no shuffling. ULB and PaySim are the public datasets obtained by hand (`scripts/download_data.py verify`); when absent their parts are skipped with a message and results are labelled by `data_kind`. The simulator part uses the frozen simulator seed 42 with at least 200,000 events. Hyperparameters: each model gets the same budget of 8 random configurations drawn from a fixed search space, chosen on validation PR-AUC; the test split is touched once.

## Method
Fit and tune on train and validation, score the test split once, compute metrics and bootstrap intervals, run the Holm-corrected paired tests and the rank-stability resampling, write `results/lab/m3_leaderboard.json` and the rank table figure from that file only.

## Baselines
Logistic regression is the baseline for every pairwise comparison. A prior-only constant scorer gives the PR-AUC floor.

## What would count as a miss
- Boosted trees do not beat logistic regression by 0.02 PR-AUC (or not at Holm p < 0.05) on a dataset: reported as a miss for that dataset with the measured gap.
- Mean tau < 0.70: the ranking is reported as unstable and no single winner is named.
- Isolation Forest not last: reported.
- The X6 upgrade uses the leaderboard winner only if thresholds 2 and 3 hold on the simulator.

## Limitations
The simulator ranking says little about real fraud; ULB has few positives so intervals are wide; PaySim and ULB are public datasets with known artefacts; hyperparameter search is small and equal across models, which favours models that are robust at defaults.

## Result
pending

## Amendments

### A1: PaySim training rows are subsampled the same way for every model (2026-12-14)
- Authorised by: the integrator (cursor), under the integrator's right to state run budgets that the pre-registration leaves open, on request REQ-12 from claude-b. This does not touch any hypothesis, metric or threshold. The owner pinned the ULB and PaySim files on 2026-12-14 (decision D-3).
- Reason: PaySim has 6,362,620 rows and the fixed hyperparameter search for five models over all of its training rows has no stated runtime. The rule is fixed now, as a deterministic data rule and not as a time trigger, so that results do not depend on how fast a machine is.
- Results seen before this amendment: none. M3 has never run on ULB or PaySim; the merged results file contains the simulator part only.
- Changes: on PaySim only, after the time-ordered 60/20/20 split is made, the training part is reduced to all of its fraudulent rows plus legitimate rows drawn at random at 20 legitimate rows per fraudulent row (seed 42, fixed in the config). The same reduced training part is used for all five models and for the prior-only scorer. The validation and test parts are used in full, with no subsampling, and all metrics, intervals and tests are computed on the full test part. The results file records the training row counts before and after, and the PaySim rows are labelled as trained on a subsample.
- Unchanged: ULB and the simulator use all training rows. The hyperparameter search, the metrics, thresholds 1 to 5 and every miss condition are as registered. Probabilities from models trained at a changed class prior are not calibrated, so only ranking metrics and validation-chosen thresholds are used from the PaySim rows; calibration is the job of M4.
