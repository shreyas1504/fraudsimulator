# Lab notebook: M3 cross-dataset leaderboard

Task `m3-leaderboard` (claude-b). Pre-registration: `docs/preregistration/m3-leaderboard.md`.
Every number below comes from `results/lab/m3_leaderboard.json` (seed 42; reproduce with `make lab-m3`
or `python experiments/m03_leaderboard.py --seed 42`). Figure: `results/lab/figures/m3_leaderboard.png`,
drawn from that file only.

## What ran
- **Simulator** (`data_kind=simulated`): the frozen simulator, seed 42, with `days: 21` (the default 14 days
  gives 140,094 events, below the pre-registered 200,000). 208,836 events, 1,616 frauds. Time-ordered split:
  125,302 / 41,767 / 41,767 rows, with 267 frauds in test.
- **ULB and PaySim: skipped.** Their files are not present (decision D-3: the checksums aren't pinned yet).
  The results file records the skip message and data_kind stays `simulated`. Both loaders are exercised by
  tests on small synthetic CSVs with the real column layouts.

## Results (simulator test split; 95% percentile bootstrap CIs, 1,000 stratified paired resamples)

| rank | model | PR-AUC | recall at 1% FPR | $ cost per 10k |
|---|---|---|---|---|
| 1 | XGBoost | 0.889 [0.857, 0.919] | 0.918 [0.884, 0.948] | 6,306 [3,569, 9,309] |
| 2 | LightGBM | 0.878 [0.844, 0.910] | 0.910 [0.876, 0.944] | 6,768 [3,996, 9,858] |
| 3 | Random forest | 0.851 [0.813, 0.887] | 0.876 [0.839, 0.921] | 8,296 [5,540, 11,512] |
| 4 | Logistic regression | 0.749 [0.702, 0.793] | 0.783 [0.738, 0.835] | 8,738 [5,918, 11,777] |
| 5 | Isolation Forest | 0.456 [0.392, 0.517] | 0.640 [0.581, 0.700] | 10,814 [7,838, 14,103] |

Prior-only floor: PR-AUC 0.0064.

## Pre-registered criteria (simulator)
1. Contract: all five pass `check_detector_contract`. **Pass.**
2. Best boosted model vs logistic regression: XGBoost is 0.140 PR-AUC higher, Holm p = 0.020. **Pass.**
3. Rank stability: mean Kendall's tau 0.997 (5th percentile 1.000) over 200 resamples. **Pass.**
4. Isolation Forest last. **Pass.**
5. Bootstrap CI known-answer check: 93 of 100 trials covered (the bar is 93, so this passes at the bar).
   Holm matches the hand example. **Pass.**

The X6 gate (thresholds 2 and 3 on the simulator) holds, so XGBoost is the leaderboard winner X6 may adopt.

## Things to know before quoting these numbers
- **XGBoost vs LightGBM is not resolved.** Their difference is 0.011 PR-AUC, CI [-0.001, 0.023], raw p 0.076,
  Holm p 0.076. "XGBoost wins" means "ranks first on this run". Tau is near 1 because most pairs are far apart,
  not because this pair is.
- **The p-value floor.** With 1,000 resamples the smallest two-sided bootstrap p is 2/1,001 ≈ 0.002, and Holm
  over 10 pairs multiplies it by up to 10. So every clearly separated pair shows Holm p ≈ 0.020. That is a
  resolution limit, not an estimate.
- **The dollar cost is dominated by the fraud amounts.** It is the realised cost of the best single
  approve/decline threshold chosen on validation: an approved fraud loses its amount and a declined good customer
  costs $25 (`configs/lab/costs.yaml`, committed before the run). Simulated cash-outs are large (lognormal around
  $400), so the cost CIs are wide and overlap for the top three models. Review and friction costs enter in M4.
- **Coverage was 93 at the bar.** While writing the unit test, I first tried a smaller, faster version of the
  check (n=4,000, 400 resamples, a 2M-row population): it covered 92 of 100. The test now runs exactly the
  pre-registered settings, which covered 96 of 100 at test seed 42 and 93 of 100 at the experiment's derived
  seed. A smaller check undercovering is the known small-sample bias of the percentile bootstrap for PR-AUC.
  Treat "≥93" as met, not comfortably exceeded.

## Design decisions made during the build (before the run)
- **Features use no customer-profile table.** The simulator's mule accounts (merchant collusion) have no row in
  the customer table, so any profile feature would be NaN for exactly those frauds and flag them by absence.
  Features come only from the event and the card's earlier events: amount, channel, hour of day, merchant
  category, the four M2 velocity features (from `offline_features`, point in time), and whether this
  country, device or IP is new for the card.
- **The chosen configuration is fitted on train only**, not refitted on train plus validation, so validation can
  set the cost threshold without leakage.
- **Determinism.** Thread counts are fixed (4). The random forest predicts on one thread, because averaging trees
  across threads changed the last bit of 4 out of 3,000 probabilities. LightGBM runs with `deterministic=True`.
  Two runs give the same results hash.
- **Logistic regression's C is passed as `alpha = 1/C`**, because scikit-learn 1.10 deprecates C. The fit is
  identical.
- **Recall at 1% FPR** flags rows strictly above the threshold, so ties never push the FPR past 1%.

## Open
- D-3: pin the ULB and PaySim checksums, then re-run `make lab-m3`. ULB and PaySim rows then appear in the same
  file with `data_kind=mixed`. On the full PaySim (6.4M rows) the random-forest search will take a long time
  (not measured yet).

## 2026-12-15: ULB and PaySim (m3-real-data, amendment A1)

Source: `results/lab/m3_leaderboard_real.json` (seed 42, configs/lab/m3_real.yaml, git_dirty false; ULB and PaySim
sha256 match data/manifest.json). The simulator part is identical to the merged `m3_leaderboard.json`. Whole run
19 min on the owner's machine (budget 60 min; volatile, not in the results hash).

| Dataset | Winner (test PR-AUC [95% CI]) | Logistic regression | Isolation Forest | Kendall τ |
|---|---|---|---|---|
| Simulator | XGBoost 0.889 [0.857, 0.919] | 0.749 | 0.456 (last) | 0.997 |
| ULB | XGBoost 0.792 [0.704, 0.871] | 0.745 | 0.049 (last) | 0.821 |
| PaySim (A1 subsample) | Random forest 1.000 [1.000, 1.000] | 0.761 | 0.008 (last) | 0.921 |

- Criteria: contract, rank stability and Isolation-Forest-last **met** on all three. Boosted beats logistic
  regression by ≥ 0.02 with Holm p < 0.05: **met** on simulator (+0.140) and PaySim (+0.239, LightGBM),
  **missed** on ULB (+0.047 but Holm p = 1.0; 75 test frauds). Bootstrap CI coverage 93/100 (bar 93): met.
- ULB: LightGBM at its searched configurations ranks 4th (0.391), far below XGBoost; the equal 8-config search
  budget hurts it on 171k rows with 0.17% fraud. Not retuned.
- PaySim: train reduced from 3,817,572 to 66,969 rows (all 3,189 frauds + 20 legit per fraud); validation and
  test full (test 1,272,524 rows, 4,254 frauds). Near-perfect scores reflect PaySim's balance-error artefact
  (listed limitation), so its ranking says little about real fraud.
- Winners for M4: simulator xgboost, ulb xgboost, paysim random_forest (metrics `<dataset>_winner`).
