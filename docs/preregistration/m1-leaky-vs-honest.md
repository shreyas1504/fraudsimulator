# Pre-registration: m1-leaky-vs-honest

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
How much of the PR-AUC reported by the repository's original fraud pipeline (`legacy/fraud_engine.py`) disappears when the same model family is evaluated honestly, and which methodological mistakes account for it?

## Hypothesis
The leaky pipeline reports a PR-AUC far above the honest one on the same data, and most of the gap comes from two causes: the label-copy bug (`predicted_fraud == Class`) and scoring on rows the model was fit on (including a threshold picked on test). Scaling on all rows and a random (non-time-ordered) split contribute smaller, positive but individually modest amounts. The honest PR-AUC is reported as measured; it is not tuned toward any target.

## Metrics
- **PR-AUC** (average precision, `sklearn.metrics.average_precision_score`) on the pipeline's own evaluation rows: all rows for the leaky pipeline (as the legacy code did), the test split only for the honest pipeline.
- **Inflation** = leaky PR-AUC minus honest PR-AUC (absolute, unit: PR-AUC points).
- **Ablation**: starting from the leaky pipeline, apply one fix at a time in this fixed order: (1) remove label-copy, (2) score held-out rows only, (3) fit the scaler on training rows inside a pipeline, (4) choose the threshold on validation instead of test, (5) replace the random split with a time-ordered split on `Time`. Each step's delta is the change in PR-AUC; the deltas must sum to the inflation (tolerance 1e-9).
- **95% CI**: percentile bootstrap, 1,000 resamples of the evaluation rows, seed 42, stratified by class so every resample contains positives.
- Secondary (reported, not gated): recall at the validation-chosen threshold, and the leaky versus honest precision at that threshold.

## Success threshold
All conditions are fixed now and are evaluated on the real ULB data when present, and separately on the labelled synthetic stand-in (`data_kind=simulated`) that CI uses:
1. Inflation >= 0.10 PR-AUC points (leaky minus honest).
2. The lower bound of the 95% bootstrap CI of the inflation is > 0.05.
3. Ablation parts sum to the total inflation within 1e-9.
4. Zero test rows in the honest pipeline's fit data (row-ID intersection is empty), and the scaler's fit data equals the training split.
5. Two runs with seed 42 give identical results hashes.
The 0.10 and 0.05 values are priors from the author's earlier experience with this code, not tuned on any run of this experiment.

## Data and split
- Primary: ULB credit-card fraud (284,807 rows, 492 positives), obtained by hand per `scripts/download_data.py verify ulb`. If absent, the documented synthetic stand-in with the same shape (30 features, the same class prior, a `Time` column) is used and every output is labelled `data_kind=simulated`.
- Honest split: time-ordered on `Time`: first 60% train, next 20% validation, last 20% test. No shuffling.
- Leaky split: random stratified 70/30 split with seed 42 and `Time` dropped, as in `legacy/fraud_engine.py`; the legacy code then writes predictions for all rows and its reported metric is computed on all rows. The leaky pipeline also picks its threshold on the test rows (a stated deviation from the legacy fixed 0.5, to match the task card).
- Seed policy: one master seed (42) for all randomness; bootstrap seed derived from it.

## Method
1. Reproduce the leaky pipeline as a faithful copy of the legacy logic and confirm the label-copy bug with a test.
2. Build the honest pipeline: time split, scaler inside an sklearn `Pipeline` fit on train only, threshold chosen on validation, metrics on test only.
3. Run the ablation in the fixed order above, each step changing exactly one thing.
4. Bootstrap the PR-AUC of each pipeline and the paired inflation (resample the same row indices for both where the row sets coincide, otherwise resample each independently and combine; the method used is recorded in the results file).
5. Write `results/lab/m1_leaky_vs_honest.json` with provenance (git SHA, config hash, data hash, seed), then generate the waterfall figure from that JSON only.

## Baselines
- The leaky pipeline is the baseline for the honest one.
- A trivial classifier (predict the training-set prior for every row) is reported alongside as the PR-AUC floor.
- The same model family (logistic regression with balanced class weights, as in the legacy code) is used in both pipelines; a gradient-boosted model is reported as a secondary row, not part of the success threshold.

## What would count as a miss
- Inflation < 0.10, or the CI lower bound <= 0.05, on either dataset: reported in the README's "What didn't work" section, with the real value, and the story is rewritten around the smaller gap.
- Ablation parts that do not sum to the total, or any test-row leakage into honest fitting: treated as a bug, the result is withdrawn, not reported.
- A real-data result that differs in sign from the synthetic one is reported side by side, not averaged.

## Limitations
- One public dataset (ULB) and a synthetic stand-in; the amount of inflation depends on how the legacy code was written and says nothing about other pipelines.
- Order of the ablation matters for how the inflation is attributed to causes; the attribution is a descriptive decomposition, not a causal estimate.
- ULB's `Time` spans two days, so the time split is short and the test fraud count is small (CI width reflects this).
- Simulated stand-in data cannot show real-world fraud behaviour.

## Result
Run on the labelled synthetic stand-in (`data_kind=simulated`): `results/lab/m1_leaky_vs_honest.json`
(seed 42). The run on the real ULB file has not been run yet (it waits on decision D-3, data checksums), so this result
does not yet say anything about real data.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Inflation >= 0.10 PR-AUC points | 0.7084 (leaky 1.0000 vs honest 0.2916) | met |
| 2 | Lower bound of the 95% CI of the inflation > 0.05 | 0.5917 | met |
| 3 | Ablation parts sum to the inflation within 1e-9 | difference 0.0 | met |
| 4 | Zero test rows in the honest fit; scaler fit on train | 0 rows; true | met |
| 5 | Two runs, identical results hash | checked by the task gate | met |

Overall: met (all five success criteria, on the stand-in data).

What the ablation showed against the hypothesis. Removing the label copy accounts for most of the gap
(0.6108), as predicted. The second prediction, that scoring on rows the model was fit on is the other
big cause, was **not supported**: scoring held-out rows only moved PR-AUC by -0.0340 (it went up), and
choosing the threshold on validation moved it by -0.0038. The second largest step was the switch to a
time-ordered split (0.1353), which the hypothesis had called small. The scaler step is negligible
(0.0000), as predicted. The ablation is a descriptive decomposition along a fixed order, not a causal
estimate, and the stand-in's drift is a modelling assumption, so the size of the time-split step follows
from that assumption.
