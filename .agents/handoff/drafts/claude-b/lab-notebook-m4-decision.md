# Lab notebook: M4 calibration and the three-way decision policy

Task `m4-decision` (claude-b). Pre-registration: `docs/preregistration/m4-decision.md`.
Every number below comes from `results/lab/m4_decision.json` (seed 42; reproduce with `make lab-m4`, about
5 seconds). Figure: `results/lab/figures/m4_decision.png`, drawn from that file only.

## Setup
- **Model.** The M3 winner (XGBoost, M3's chosen configuration and seed) is refitted on the same 21-day
  simulator data and split as M3. Its validation PR-AUC, 0.8774, matches the value M3 recorded exactly
  (`val_pr_auc_matches_m3: true`). The M3 results file is part of this run's data hash.
- **Calibration.** Platt scaling and isotonic regression are fitted on validation. The policy uses whichever has
  the lower 5-fold cross-fitted Brier score inside validation (isotonic 0.002016, Platt 0.002029), so the test
  split is touched once.
- **Costs** (`configs/lab/costs.yaml`, committed in M3 before any run): c_r = 1, c_f = 2, c_d = 25 and
  s = 0.95, in USD. An approved fraud loses its amount.
- **The three-way policy** is chosen on validation as the cheaper of two candidates. One is the amount-aware
  expected-cost rule. The other is the best pair of probability cut-offs, a search that includes the best single
  threshold. **The expected-cost rule was chosen.** Validation cost: 7,061 USD against 10,814 USD for the best
  cut-off pair and 19,592 USD for the best single threshold.
- **Data.** ULB and PaySim are skipped: they have no M3 winner yet (D-3).

## Results (simulator test split: 41,767 rows, 267 frauds; 95% paired bootstrap CIs, 1,000 resamples)

| policy | cost per 10k (USD) |
|---|---|
| approve all | 13,627 [9,937, 18,153] |
| best single threshold (p ≥ 0.0795 declines) | 6,306 [3,645, 9,756] |
| two-way expected cost (no step-up) | 2,768 [1,533, 4,212] |
| **three-way expected cost** | **1,873 [1,148, 3,017]** |

- **Saving, three-way vs best single threshold: 4,433 USD per 10k [2,059, 7,499].**
- **The step-up arm's own share** (three-way vs two-way expected cost): **895 USD per 10k [139, 1,896]**. This
  is a decomposition I added; it is not a pre-registered metric. Most of the saving comes from deciding by
  amount, not from the step-up. The step-up adds a smaller saving that is still clearly positive.
- The three-way policy steps up 204.7 and declines 45.7 payments per 10,000.

### Calibration (test split)
| scores | Brier | reliability error (ECE, 10 equal-mass bins) |
|---|---|---|
| raw XGBoost | 0.001543 | 0.00018 |
| Platt | 0.001523 | 0.00063 |
| isotonic (chosen) | 0.001592 | 0.00070 |

## Pre-registered criteria (simulator)
1. Chosen calibrator ECE ≤ 0.02: **pass** (isotonic, 0.0007).
2. Never worse than the single threshold on validation (true by construction), and the test saving is positive
   with the CI lower bound above 0: **pass** (lower bound 2,059).
3. Property tests: **pass** (`tests/fraudlab/m4_decision/test_costs_and_policy.py`, 200 Hypothesis examples
   each).
4. Every sensitivity cell is reported: **pass** (25 cells; no CI includes 0, so none are starred).

X6 may adopt the policy: threshold 2 holds on the simulator.

## Hypothesis check (not criteria)
- **"Isotonic beats Platt on Brier": not supported.** On test, Platt (0.001523) beats isotonic (0.001592), and
  the raw scores (0.001543) are already well calibrated. The cross-fitted choice inside validation picked
  isotonic by a margin of 0.000013. XGBoost with `scale_pos_weight = 1` is close to calibrated already, so
  calibration has little to fix here.
- **"The saving shrinks as s falls": supported** in every c_f column. For example, at c_f = 2 it falls from 4,780
  at s = 1.0 to 2,923 at s = 0.5.
- **"The saving shrinks as c_f rises": mostly supported.** It falls from c_f = 0.5 to 5 in every row. At
  c_f = 10 it rises again at s = 0.5 (3,172 against 2,833 at c_f = 5), because the policy then steps up less
  and declines more.
- **Pareto.** Deciding with c_f scaled by 0.25 to 64 traces cost against step-up volume: 344 step-ups per 10k at
  2,036 USD down to 0 step-ups at 2,768 USD. The default c_f gives the cheapest point (205 step-ups, 1,873
  USD). The best single threshold (0 step-ups, 6,306 USD) is dominated by the amount-aware rule with no
  step-ups.

## Notes
- The step-up is costed in expectation: a fraction s of stepped-up frauds is stopped. Realised costs are
  therefore deterministic given the labels.
- Simulated fraud amounts are large (cash-outs around 400 USD), which is why amount-aware decisions matter
  so much here. Real portfolios differ.
- Runtime: about 5 seconds.

## 2026-12-15: m4-real-data (decision policy on ULB and PaySim)

Results: `results/lab/m4_decision_real.json` (seed 42, produced at aefc6e8). Config `configs/lab/m4_real.yaml` takes `m4_decision.yaml` as its base, unchanged; only the data changes. Each model is the dataset's M3 winner, read from `results/lab/m3_leaderboard_real.json`. PaySim is refitted on the same A1 subsample M3 used (66,969 training rows), with the rule read from that file. The validation PR-AUC matches M3's on both datasets.

| | ULB (xgboost) | PaySim (random_forest) |
|---|---|---|
| test rows / frauds | 56,961 / 75 | 1,272,524 / 4,254 |
| calibrator chosen | platt, ECE 0.00015 | isotonic, ECE 0.0000 |
| best single threshold, cost per 10k | 671.6 | 106,157.4 |
| three-way (chosen mode: expected cost), cost per 10k | 501.9 | 5,916.9 |
| saving per 10k [95% CI] | 169.76 [-46.65, 607.23] | 100,240.45 [19,981.07, 207,579.68] |
| ECE <= 0.02 | met | met |
| never worse on validation | met | met (see below) |
| saving CI above 0 | **missed** | met |

- ULB misses the saving criterion. The point estimate is positive, but with 75 test frauds the interval includes 0. All 25 sensitivity cells include 0 too. This is not retuned.
- On PaySim, the saving comes from using the amount, not from step-ups. The three-way rule picks the expected-cost mode and makes no step-ups, so it equals the two-way expected-cost rule (difference 0). PaySim amounts are large, so per-10k figures run to five or six digits. These costs are the assumed ones from `configs/lab/costs.yaml`.
- Rounding fix: the first run reported PaySim as missing "never worse on validation". Both policies cost exactly 0 on validation (calibrated p = 1 on every validation fraud), but the single-threshold total summed to -3.6e-7, and the fixed 1e-9 tolerance read that as a miss. The comparison now uses a tolerance of max(1e-9, 1e-12 x the validation cost table's absolute sum), with a test (`test_never_worse_allows_only_the_rounding_of_large_cost_totals`). It can only change an outcome when the two totals are equal up to rounding. The simulator M4 metrics re-run identical to the merged `m4_decision.json`.
- Memory: the bootstrap count matrix for PaySim's test split would be about 10 GB, so `_boot_cis` draws the same resamples in blocks when the matrix is over 1e8 cells. Below that (the simulator and ULB) the computation is unchanged.
