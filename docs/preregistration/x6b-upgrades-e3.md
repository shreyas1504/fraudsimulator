# Pre-registration: x6b-upgrades-e3

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
With the three mechanisms found in the X6 lab notebook fixed by rules stated here, do the lab's upgrades (XGBoost behavioral model, calibrated three-way cost policy, grounded intent verifier) improve AgentGuard's north star over launch 1 on a fresh split E3 that no earlier experiment touched?

## Hypothesis
With the fixes, the upgraded system catches at least as many attacks as launch 1 under the same friction rule, with no more confirmations and no more false blocks, and keeps p99 latency under the bound. X6 was a regression, so a null or negative result is plausible and will be reported as such.

## Metrics
- The X3 north-star metric: macro-average catch rate over the seven AgentPay-Bench attack types, an attack session counting as caught if it is declined or stepped up and the simulated human rejects it.
- Confirmations per 1,000 benign payments, reported in two parts that sum to the total: **rule-floor confirmations** (a step-up forced by an L1 to L3 rule regardless of the score) and **score confirmations** (a step-up caused by the L4 score or the decision policy).
- False-block rate: declined benign sessions over all benign sessions.
- p99 decision latency in ms, excluding the optional LLM call, as in X3.
- Paired bootstrap difference (upgraded minus launch 1) of the macro catch rate: 1,000 resamples of sessions within each attack type, seed 42, percentile 95% CI, as in X3.
- Every metric for both systems on E3, each with a 95% CI computed the same way.

## Success threshold
All fixed now, before any E3 data exists. Criteria 1, 2, 4 and 5 restate the X6 pre-registration unchanged. Criterion 3 is split in two so that the friction calibration measures the score (fix A below) while the PRD's constraint is still checked on the total.
1. Non-inferiority: the lower bound of the 95% CI of the paired macro-catch-rate difference is at least -0.01.
2. Improvement claim (only if made): the point estimate of the difference is at least +0.02 and the CI lower bound is above 0; otherwise the result is reported as no demonstrated improvement.
3. Friction, for both systems at their calibrated operating points on E3:
   - 3a. Score confirmations are at most 2 per 1,000 benign payments.
   - 3b. Total confirmations (rule floor plus score) are at most 2 per 1,000 benign payments. This is the PRD north-star constraint (docs/PRD.md, "North-star metric").
4. p99 decision latency under 50 ms with the upgrades on (PRD guardrail).
5. False-block rate on benign sessions at most 0.001 for the upgraded system (PRD guardrail).

The margins are the X6 stated priors and the PRD thresholds, not tuned. The overall verdict is "met" only if criteria 1, 3a, 3b, 4 and 5 are all met; criterion 2 decides only whether an improvement is claimed.

## Data and split
Simulated only, from the generators frozen at tag `x1-frozen` (`configs/agentguard/sim.yaml`), with the split sizes of `configs/agentguard/eval.yaml`.
- **Fitting:** the X3 development split, unchanged. Launch 1's L4 refit must be identical to X3's.
- **C3 (calibration):** simulator seed 9101; 5,000 benign sessions and 1,000 attack sessions per type, variants 1 to 3. Used for the isotonic fit, the three-way choice and every system's step-up threshold, and nothing else.
- **E3 (evaluation):** simulator seed 9102; 5,000 benign sessions and 1,000 attack sessions per type, variants 1 to 5. Variants 4 and 5 are held out of every fitting and calibration step. Used once.
- No seed used by X3, X6 (9001, 9002) or the X6 dry run (7001, 7002) is reused; E2 and C2 are never reused.
- Before any upgrade code changes, the E3 and C3 generation is committed with a manifest (seeds, counts and sha256 of each split), as task acceptance 1 requires.

## Method
The three fixes are rules, fixed here; none has a parameter chosen on C3 or E3.
- **Fix A, rule-floor step-ups get their own line in the friction budget.** A step-up forced by a rule is labelled `rule_floor` in the reason trace. For every system, the step-up threshold is the lowest threshold on C3 at which score confirmations are at most 2 per 1,000 benign payments; rule-floor confirmations do not enter that choice. Rule-floor confirmations are still counted and reported, and still count in criterion 3b. The L2 rules themselves are unchanged.
- **Fix B, calibrate at a stated deployment base rate.** The isotonic calibrator is fitted on C3 with sample weights such that (i) each session's payments share a total weight of 1, so a session that submits many payments does not count many times, and (ii) attack sessions carry 30% of the total weight and benign sessions 70%. The 30% is the session attack rate of the frozen simulator (`attack_rate: 0.30` in `configs/agentguard/sim.yaml` at `x1-frozen`), a stated prior that predates X6. Unweighted, C2 was 77% fraud by payment.
- **Fix C, monotone constraints on the XGBoost risk features.** Every one of the 12 L4 features gets a monotone constraint of +1 (risk never falls when the feature rises). The sign comes from launch 1's default L4 weights (`DEFAULT_WEIGHTS` in `agentguard/layers/l4_behavior.py`), which are stated priors, not fitted, and are all positive. The M3 XGBoost hyperparameters are otherwise unchanged.
- **Order:** commit the C3/E3 manifest; implement the fixes behind the existing `upgrades:` flags (all off by default) with unit tests; fit on the X3 development split; calibrate both systems on C3 with the same rule (fix A); evaluate both once on E3; write `results/agentguard/x6b_upgrades_e3.json` with both systems' metrics, the paired difference and the per-criterion verdicts. `experiments/x6b_upgrades_e3.py --seed 42` reproduces it.
- **Flag checks:** with the upgrades off, every X2 and X3 test passes. With them on, every X2 and X3 test passes or each failure is recorded in the results with its mechanism. The three tests that failed with the upgrades on in X6 (the L4 ordering test, the two-store decision test and the SDK docstring example) are named in the results with their outcome.

## Baselines
- Launch-1 AgentGuard (the X3 configuration), calibrated on C3 with the same rule (fix A). This is the system the paired difference is computed against.
- Launch-1 AgentGuard with X3's original friction rule (total confirmations within 2 per 1,000), reported alongside so that the effect of fix A on launch 1 is visible.
- Approve-all and the amount-threshold rule, as in X3.

## What would count as a miss
- Non-inferiority failing: reported as a regression, and the upgrades stay off by default.
- No improvement beyond noise: reported as no demonstrated improvement in "What didn't work"; an acceptable outcome.
- Criterion 3b failing while 3a holds: reported as a miss of the PRD friction constraint caused by the rule floor, with the rule-floor rate on E3. The L2 rules are not changed as part of this experiment.
- Any use of E3 to choose a parameter, a fix or a seed invalidates the run; a new pre-registration with a new split is required. There is no E4 inside this task.

## Limitations
- Same simulator and attack families as launch 1 and X6, so any improvement is relative to this benchmark only.
- The 30% base rate is the simulator's, not a measured real-world rate; the calibrated probabilities are calibrated to the benchmark at that rate, not to deployment.
- Fix A changes what the friction calibration optimises, not the rules that cause the friction; if the rule floor alone exceeds 2 per 1,000, criterion 3b fails for every system.
- The fixes come from X6's E2 run, so the choice of what to fix was informed by E2. E3 is fresh, which keeps the measurement honest, but the hypothesis is not independent of X6.

## Result
Measured by `experiments/x6b_upgrades_e3.py` (seed 42) on the fresh evaluation split E3 (seed 9102), used once, with
every choice made on C3 (seed 9101): `results/agentguard/x6b_upgrades_e3.json`. The earlier X6 run on E2 is
`results/agentguard/x6_upgrades.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Non-inferiority: CI lower bound of the paired macro-catch difference >= -0.01 | +0.0203 (95% CI 0.0169 to 0.0240); upgraded 0.8803 against launch 1 0.8600 | met |
| 2 | Improvement claim: point estimate >= +0.02 and CI lower bound > 0 | +0.0203, lower bound 0.0169 | met (improvement claimed) |
| 3a | Score confirmations <= 2 per 1,000 benign payments, both systems | launch 1 0.1521, upgraded 0.4562 | met |
| 3b | Total confirmations <= 2 per 1,000 benign payments, both systems (PRD) | launch 1 2.4331, upgraded 4.5620 | **missed** |
| 4 | p99 latency under 50 ms with the upgrades on | 1.2009 ms (volatile) | met |
| 5 | False-block rate <= 0.001 for the upgraded system | 0.0000 (0 of 5,000) | met |

Overall: missed. The three fixes turn X6's regression into a measured improvement in catch rate, but total friction
breaks the PRD constraint: the rule floor alone asks for 4.1058 confirmations per 1,000 benign payments with the upgrades
on (launch 1: 2.2810), so even launch 1 is over the limit on E3. With the upgrades on, 12 X2/X3 tests also fail on
behaviour. By the pre-registered rule the upgrades stay off by default (`enable_upgrades_by_default` is false).

The overall verdict is computed from criteria 1, 2, 3a, 3b and 5 only. Criterion 4 (p99 latency) is a volatile timing
metric: it depends on the machine's clock, so the results file keeps it apart from `preregistered_criteria` (as
`latency_criterion`) and outside the results hash, and it does not enter the overall verdict. It was met in this run.
