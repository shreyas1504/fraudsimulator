# Pre-registration: m6-redteam

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
How much can a black-box attacker who changes only realistic transaction features evade the best leaderboard model as the query budget grows, and does adversarial retraining reduce evasion at acceptable accuracy cost?

## Hypothesis
Evasion rises with the query budget; adversarial retraining on the evasions found reduces evasion at a fixed budget while costing only a little clean PR-AUC.

## Metrics
- **Evasion rate**: fraction of fraudulent test transactions the attacker turns into an undetected one (score below the operating threshold) within the budget, per budget Q in {10, 50, 250, 1000} queries.
- Attacker constraints: only amount (within +/-20%), time of day (shift up to 6 hours), merchant category (to an allowed neighbour category) and splitting one purchase into up to 3 parts may change; every history feature is fixed.
- **Clean cost**: change in test PR-AUC after retraining.
- 95% CI by bootstrap over the attacked transactions (1,000 resamples).

## Success threshold
All fixed now:
1. The attacker never violates a constraint (property test over random budgets).
2. Evasion is non-decreasing in the budget.
3. Evasion at Q = 1000 against the undefended model is at least 0.30 (otherwise the attack is not demonstrating a problem; reported as such).
4. Adversarial retraining lowers evasion at Q = 1000 by at least 0.10 absolute, with a clean PR-AUC loss of at most 0.02.
Thresholds 3 and 4 are stated priors.

## Data and split
Simulator events, time-ordered 60/20/20. The attacker is developed and the retraining evasions are collected on the training and validation periods; evasion is reported on 2,000 fraudulent test transactions sampled once with seed 42. The model is the M3 winner at the operating threshold that flags 1% of legitimate validation rows (the M3 convention).

## Method
Implement the constrained search attacker (random search plus local perturbation, query-counted), run at each budget, retrain with the found evasions added as labelled fraud, rerun the attack with fresh seeds, write `results/lab/m6_redteam.json`.

## Baselines
Random perturbation within the same constraints and budget; the undefended model.

## What would count as a miss
- Evasion at Q = 1000 below 0.30: reported (the model is robust to this attacker class, or the attacker is weak).
- Retraining lowering evasion by less than 0.10 or costing more than 0.02 PR-AUC: reported as a miss.
- Evasion decreasing with budget: a bug in the budget accounting.

## Limitations
A search attacker on a simulator; a real adversary can change features this one cannot and can adapt to retraining. Evasion is measured against a fixed threshold.

## Result
Measured by `experiments/m06_redteam.py` on all 267 fraudulent test transactions (deviation from 2,000 accepted in
D-11): `results/lab/m6_redteam.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | The attacker never violates a constraint | 0 violations; property test passes | met |
| 2 | Evasion non-decreasing in the budget | search attacker 0.1273 / 0.2172 / 0.2322 / 0.2397 at Q = 10 / 50 / 250 / 1000 | met |
| 3 | Evasion at Q = 1000 against the undefended model >= 0.30 | 0.2397 (CI 0.1910 to 0.2921) | **missed** |
| 4 | Retraining lowers evasion at Q = 1000 by >= 0.10 with clean PR-AUC loss <= 0.02 | reduction 0.0337 (CI -0.0075 to 0.0749); PR-AUC loss 0.0272 | **missed** |

Overall: partly met. The attack is correct and monotone, but this constrained attacker turns fewer than a quarter of the
frauds into misses, and adversarial retraining buys little robustness (its CI includes 0) at more clean PR-AUC than the
pre-registered budget. Both misses are reported, not retuned; with n = 267 the intervals are wide.
