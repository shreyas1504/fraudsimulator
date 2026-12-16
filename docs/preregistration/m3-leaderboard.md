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
Measured by `experiments/m03_leaderboard.py` (seed 42). Simulator: `results/lab/m3_leaderboard.json`. Simulator, ULB
and PaySim together (real files pinned in `data/manifest.json`, PaySim trained on the amendment A1 subsample):
`results/lab/m3_leaderboard_real.json`.

| # | Criterion | Simulator | ULB | PaySim |
| --- | --- | --- | --- | --- |
| 1 | Every model passes the detector contract | met | met | met |
| 2 | Best boosted beats logistic regression by >= 0.02 PR-AUC at Holm p < 0.05 | met: XGBoost +0.1398, p 0.0200 | **missed**: XGBoost +0.0469, Holm p 1.0000 | met: LightGBM +0.2391, p 0.0200 |
| 3 | Mean Kendall's tau >= 0.70 | met: 0.9970 (5th pct 1.0000) | met: 0.8210 (5th pct 0.5900) | met: 0.9209 (5th pct 0.8000) |
| 4 | Isolation Forest has the lowest PR-AUC | met | met | met |
| 5 | Bootstrap CI covers a known answer in >= 93 of 100 trials; Holm equals a hand example | met: 93 of 100; Holm example met | (global) | (global) |

PR-AUC on test, best first. Simulator: XGBoost 0.8891, LightGBM 0.8781, random forest 0.8511, logistic regression
0.7493, Isolation Forest 0.4562 (prior floor 0.0064). ULB: XGBoost 0.7917, random forest 0.7909, logistic regression
0.7448, LightGBM 0.3905, Isolation Forest 0.0489. PaySim: random forest 1.0000, LightGBM 0.9998, XGBoost 0.9997, logistic
regression 0.7607, Isolation Forest 0.0082.

Overall: partly met. Every criterion holds on the simulator and PaySim; on ULB boosting's gap over logistic regression
is not significant after Holm correction (75 test frauds), so no boosted-tree claim is made for ULB. The hypothesis that
boosted trees rank above random forest holds on the simulator only: random forest is level with them on ULB and first on
PaySim, where three models are within 0.0003 of a perfect score. X6 may use the leaderboard winner, because thresholds 2
and 3 hold on the simulator.

## Amendments

### A1: PaySim training rows are subsampled the same way for every model (2026-12-14)
- Authorised by: the integrator (cursor), under the integrator's right to state run budgets that the pre-registration leaves open, on request REQ-12 from claude-b. This does not touch any hypothesis, metric or threshold. The owner pinned the ULB and PaySim files on 2026-12-14 (decision D-3).
- Reason: PaySim has 6,362,620 rows and the fixed hyperparameter search for five models over all of its training rows has no stated runtime. The rule is fixed now, as a deterministic data rule and not as a time trigger, so that results do not depend on how fast a machine is.
- Results seen before this amendment: none. M3 has never run on ULB or PaySim; the merged results file contains the simulator part only.
- Changes: on PaySim only, after the time-ordered 60/20/20 split is made, the training part is reduced to all of its fraudulent rows plus legitimate rows drawn at random at 20 legitimate rows per fraudulent row (seed 42, fixed in the config). The same reduced training part is used for all five models and for the prior-only scorer. The validation and test parts are used in full, with no subsampling, and all metrics, intervals and tests are computed on the full test part. The results file records the training row counts before and after, and the PaySim rows are labelled as trained on a subsample.
- Unchanged: ULB and the simulator use all training rows. The hyperparameter search, the metrics, thresholds 1 to 5 and every miss condition are as registered. Probabilities from models trained at a changed class prior are not calibrated, so only ranking metrics and validation-chosen thresholds are used from the PaySim rows; calibration is the job of M4.
