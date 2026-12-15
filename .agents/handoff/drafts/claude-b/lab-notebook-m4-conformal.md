# Lab notebook: m4-conformal (split conformal false-alert control)

All numbers are from `results/lab/m4_conformal.json` (seed 42, config hash `33a1654f...`, clean
git tree; the provenance block records the SHA and data hash). Simulator only: ULB and PaySim have
no M3 winner yet (D-3), so they were skipped and the skip is listed in the results limitations.

## What ran
`python experiments/m04_conformal.py --seed 42` per `docs/preregistration/m4-conformal.md`.
Scores: the M3 winner (XGBoost), refitted as in M4; its validation PR-AUC 0.877 matches what M3
recorded exactly. 82,941 legitimate validation+test rows, split 50/50 at random 1,000 times
(seeds 3000-3999): 41,470 calibration and 41,471 test rows per split.

## Results (pre-registered criteria: all pass)
| alpha | mean false-alert rate | se | 95th pct | share within alpha + 3 binomial sd |
|---|---|---|---|---|
| 0.01 | 0.00996 | 0.000022 | 0.01109 | 0.981 |
| 0.05 | 0.04993 | 0.000050 | 0.05264 | 0.980 |
| 0.10 | 0.09997 | 0.000069 | 0.10347 | 0.973 |

1. Mean at most alpha + 2 se: pass for all three alphas.
2. At least 90% of splits within alpha + 3 binomial sd: pass (97.3% to 98.1%).
3. Drift at delta 2.0, alpha 0.05: false-alert rate 0.444, 8.88x alpha (needed at least 2x): pass.

Drift (mean over the 1,000 splits, shift in calibration sd on the logit scale):
| alpha | delta 0.5 | 1.0 | 2.0 |
|---|---|---|---|
| 0.01 | 0.0284 | 0.0671 | 0.2385 |
| 0.05 | 0.1106 | 0.2036 | 0.4441 |
| 0.10 | 0.1910 | 0.2914 | 0.6362 |

## Baselines
Naive quantile (no (n+1) correction): 0.00998 / 0.04996 / 0.09999. Full-set fixed threshold (no
split): 0.00998 / 0.04997 / 0.09998. At about 41,000 calibration rows the correction is too small to
see; the conformal guarantee matters for small calibration sets, not here.

## Supplementary (not a criterion): time order
Calibrating on the legitimate validation period and testing on the later legitimate test period
(no shuffling) gives 0.0113 / 0.0539 / 0.1023 at alpha 0.01 / 0.05 / 0.10: above alpha in each case,
because the simulator drifts over time. The guarantee assumes exchangeability, and time order breaks it.

## Surprises
- The baselines are indistinguishable from conformal at this size; the method's value here is the
  stated guarantee and its failure mode, not a better number.
- Shift sensitivity is large: even delta 0.5 more than doubles the rate at alpha 0.05 (0.111).

## 2026-12-15: m4-real-data (conformal on ULB and PaySim)

Results: `results/lab/m4_conformal_real.json` (seed 42, produced at aefc6e8). The base is `m4_conformal.yaml`, unchanged. The models are the M3 real-data winners, refitted as M3 did them; the validation PR-AUC matches M3's.

| | ULB | PaySim |
|---|---|---|
| legitimate rows (validation + test) | 113,791 | 2,540,024 |
| mean false-alert rate, alpha 0.01 / 0.05 / 0.10 | 0.00996 / 0.04994 / 0.09997 | 0.00982 / 0.03512 / 0.03512 |
| mean within alpha + 2 se (all alphas) | met | met |
| >= 90% of splits within binomial bound (all alphas) | met | met |
| drift (alpha 0.05, delta 2.0): rate, ratio to alpha | 0.604, 12.1x: met | 1.000, 20.0x: met |
| time-ordered diagnostic, alpha 0.01 / 0.05 / 0.10 | 0.0081 / 0.0387 / 0.0788 | 0.0057 / 0.0331 / 0.0331 |

- PaySim's rates at alpha 0.05 and 0.10 are the same (0.0351). The random-forest scores are tied at their lowest value for about 96.5% of legitimate rows, and the conformal threshold cannot split a tie, so the guarantee holds but is conservative there.
- Time-ordered, without shuffling, both datasets stay under alpha. These are real time orders, unlike the simulator's built-in drift.
