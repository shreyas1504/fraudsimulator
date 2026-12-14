# Lab notebook: m6-redteam (constrained black-box attacker)

All numbers are from `results/lab/m6_redteam.json` (seed 42, config hash `01514ad4...`, clean git
tree; the provenance block records the SHA and data hash). Simulated data only.

## What ran
`python experiments/m06_redteam.py --seed 42` per `docs/preregistration/m6-redteam.md`.
Model: the M3 winner (XGBoost), refitted as in M4; the threshold flags 1% of legitimate validation
rows (0.0251). The attacker sees scores and may change only the amount (+/-20%), the time of day
(+/-6 h), the merchant category (to a neighbour in the stated map) and split the purchase into up to
3 parts; history features stay fixed except what a split itself creates (velocity, first-seen).
Each scored row is one query; a split evades only if every part does.

**Deviation:** the pre-registration planned 2,000 test frauds; the test period holds only 267, so
all 267 were attacked (stated in the results limitations; D-11).
**Interpretation stated before the run:** "evasion" counts frauds the model flagged before the attack
and the attacker turned into unflagged ones, over all sampled frauds; 246 of 267 were flagged before.

## Results (evasion rate, 95% bootstrap CI over the 267 attacked frauds)
| arm | Q=10 | Q=50 | Q=250 | Q=1000 |
|---|---|---|---|---|
| undefended, search | 0.127 | 0.217 | 0.232 | 0.240 [0.191, 0.292] |
| undefended, random | 0.139 | 0.199 | 0.232 | 0.232 [0.184, 0.281] |
| retrained, search | 0.067 | 0.161 | 0.202 | 0.206 [0.161, 0.255] |
| retrained, random | 0.052 | 0.127 | 0.172 | 0.187 [0.142, 0.236] |

Pre-registered criteria:
1. Constraints never violated: **pass** (property test; 0 violations counted in the run).
2. Evasion non-decreasing in the budget: **pass** for all four arms.
3. Undefended evasion at Q=1000 at least 0.30: **miss** (0.240). Reported as pre-registered: within
   these constraints this attacker class reaches about a quarter of the frauds and then plateaus.
4. Retraining lowers evasion at Q=1000 by at least 0.10 with at most 0.02 PR-AUC loss: **miss** on
   both counts: reduction 0.034 [-0.007, 0.075], clean test PR-AUC 0.889 -> 0.862 (-0.027).

## Retraining
485 of 1,278 flagged training+validation frauds were evaded (search, Q=1000); their 919 feature
rows (all parts) were added as fraud. The retrained model's threshold at the same 1% legitimate
rate rose to 0.0958.

## Surprises
- Evasion saturates early: most of it is reached by Q=50, and random search does about as well as
  local search (0.232 vs 0.240 at Q=1000). The reachable set is small and easy to find.
- Splitting does most of the work: 58% of the undefended search evasions are splits.
- Retraining moved the threshold a lot and cost more clean PR-AUC than it bought in robustness.

## Open
- D-11: accept n = 267, or amend the pre-registration (e.g. a longer simulation for M6 only).
