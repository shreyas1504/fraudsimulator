# Lab notebook entry (draft for docs/lab-notebook.md): M1 leaky vs honest, 2026-12-14

Author: claude-b. Source of every number: `results/lab/m1_leaky_vs_honest.json` (seed 42,
`data_kind=simulated`, git SHA in its provenance). Values below are quoted from that file with the
key named; the integrator should render them from the JSON, not copy them.

## What I did
- Kept `score_transactions` from `legacy/fraud_engine.py` verbatim in `fraudlab/eval/leaky.py`
  (a diff check confirms it is byte-identical apart from lint markers).
- Built the honest pipeline (`fraudlab/eval/honest.py`) and a generic 5-flag pipeline spec for
  the ablation (`fraudlab/eval/ablation.py`). The ablation's end state is checked to reproduce
  the standalone honest pipeline exactly, and its start the leaky one.
- Wrote a ULB-shaped stand-in generator (`fraudlab/data/ulb.py`) because ULB is not on this
  machine (D-3). Its parameters were fixed once, before the first run, and not tuned.

## What came out (stand-in, seed 42)
- `leaky_pr_auc` is exactly 1: the label-copy bug makes the "prediction" the label.
- `honest_pr_auc` with CI, and `inflation_pr_auc` with CI: all four checkable pre-registered
  criteria are true in `metrics.preregistered_criteria` (determinism is checked by the gate).
- Ablation (`metrics.ablation.value`, delta = PR-AUC removed by each fix):
  1. label copy: by far the largest part.
  2. scoring held-out rows only: NEGATIVE delta (held-out PR-AUC was higher than all-rows
     PR-AUC). The hypothesis said this would be a major cause; it was not. A balanced logistic
     regression on 29 features and ~200k rows barely overfits, so scoring its own training rows
     does not flatter it. Expect this to differ for high-capacity models (M3).
  3. scaler fit on all rows: essentially zero (order 1e-5). Expected: standardization statistics
     from 285k rows barely move when 30% are removed.
  4. threshold on validation: PR-AUC is threshold-free, so the only PR-AUC change comes from the
     smaller training set (validation carved out of train); recall and precision at the
     threshold move a lot more (`recall_after`, `precision_after`).
  5. time-ordered split: the second largest part, but on the stand-in this is driven by the
     tactic-drift assumption in the generator, so it is not evidence about real data.
- Secondary: `honest_gbm_pr_auc` (default HistGradientBoosting) came out BELOW the logistic
  regression on the stand-in. Not investigated (not part of the success threshold); worth a look
  in M3 (defaults, class imbalance handling, early stopping on a random validation slice).
- Floor: `trivial_prior_pr_auc` equals the test fraud rate, as it must.

## Hypothesis vs result
- Hit: inflation well above the threshold, CI lower bound well above 0.05, ablation sums exactly.
- Miss (partial): the hypothesis named "label copy" AND "scoring on fit rows" as the two main
  causes. On this data, label copy dominates and scoring on fit rows goes the other way; the time
  split, which the hypothesis called modest, is second (with the drift caveat above).

## Dead ends / notes
- First determinism test failed only because the two runs wrote different figure paths into the
  envelope's `artifacts`; fixed the test fixture to use identical paths (the comparison is still
  the full results hash).
- To do when ULB is present (D-3): `python experiments/m01_leaky_vs_honest.py --seed 42 --data ulb`
  writes `results/lab/m1_leaky_vs_honest_ulb.json`; the pre-registration requires reporting it side
  by side with the stand-in, not averaged.

## 2026-12-14: real ULB run (m1-real-ulb)

Source: `results/lab/m1_leaky_vs_honest_ulb.json` (seed 42, data_kind public_third_party, ULB sha256 76274b69…
matching data/manifest.json, git_dirty false). The simulator result is unchanged and stays the headline for
the stand-in; this file is the real-data counterpart. Same config, same ablation order, nothing retuned.

- Leaky PR-AUC 1.000, honest 0.744; inflation 0.256 [0.137, 0.364] (1,000 bootstrap resamples).
- Pre-registered conditions: inflation ≥ 0.10 **met**; CI low > 0.05 **met**; ablation sums to inflation
  within 1e-9 **met** (difference 0.0); no test rows in fit and scaler on train **met**; determinism by the gate.
- Ablation (contribution to inflation, in the registered order): remove label copy +0.251; score held-out
  rows only +0.051; scaler inside pipeline −0.005; threshold on validation −0.008; time-ordered split −0.032.
- Differences from the simulator: the copied label is again the dominant cause, but scoring training rows
  inflates on real data (simulator: −0.034), and the time-ordered split slightly *raises* the honest score
  (simulator: +0.135). The simulator's large split effect came from its built-in drift assumption; ULB's two
  days show no such drift. Honest test split holds 75 frauds, so the honest PR-AUC is noisy.
- Secondary (not a criterion): default HistGradientBoosting honest PR-AUC 0.385, below logistic regression.
- Deviation: the card asked for data_kind `real`; the results contract only allows `public_third_party`
  for ULB, and contracts are not changed by workers, so the contract's value is used.
