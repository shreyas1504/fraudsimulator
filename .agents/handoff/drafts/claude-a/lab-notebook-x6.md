# Lab notebook: X6, the lab's upgrades in AgentGuard (x6-upgrades)

Pre-registration: `docs/preregistration/x6-upgrades.md`. Results: `results/agentguard/x6_upgrades.json`. Provenance: git `e7b7d22`, clean tree; config hash `424c4898…`; data hash `cb1a47a8…`; seed 42. The gate reran the experiment twice at `975aaa0` with the same results hash (`cb290544…`), and that hash includes the fitted XGBoost model's sha256.

## What was built
- **L4 upgrade (M3):** the XGBoost configuration M3 selected on the simulator, read from `results/lab/m3_leaderboard.json`, fitted with the lab's `XGBoostDetector` on the same X3 development rows as launch 1's logistic model. It sits behind the `Detector` interface and is saved as XGBoost JSON at `results/agentguard/x6_upgrades/l4_xgboost.json`.
- **Decision upgrade (M4):** `CalibratedThreeWayPolicy`. An isotonic calibrator (M4's choice on the simulator), then the lab's `ThreeWayPolicy`, whichever is cheaper on C2: the expected-cost rule or the best cut-off pair. AgentGuard's rule floor and friction gate are kept.
- **Intent upgrade (M6):** `GroundedIntentVerifier`. Numbers in item names are compared at their written precision with M6's `number_matches`, so "1L" matches "1.0L" but not "1.5L". Everything else is launch 1's.
- **Flags:** a policy `upgrades:` section, all off by default. `AGENTGUARD_UPGRADES=<overlay>` turns them on wherever a policy loads. The experiment writes the overlay to `results/agentguard/x6_upgrades/upgrades.json`.

## Protocol as run
- The X3 development split is used for fitting only, and launch 1's L4 refit is identical to X3's.
- C2 (seed 9001) is used for the isotonic fit, the three-way choice and every system's friction threshold.
- E2 (seed 9002, 38,562 payments, variants 4-5 held out of everything before) was used once.

## Result (pre-registered): regression
| | launch 1 | upgraded |
|---|---|---|
| Macro catch rate (E2) | 0.8601 [0.8590, 0.8616] | 0.8451 [0.8424, 0.8476] |
| Confirmations per 1,000 benign | 3.04 | 3.50 |
| False-block rate (benign sessions) | 0.0094 (47/5000) | 0.0000 (0/5000) |
| p99 latency | 1.7 ms | 2.2 ms |

- **Paired difference (upgraded − launch 1):** −0.0150 [−0.0180, −0.0123].
- **Non-inferiority fails** (the CI's lower bound is below −0.01), so the verdict is **regression** and the upgrades **stay off by default**.
- **Friction:** both systems exceed 2 confirmations per 1,000 on E2.
- **False blocks:** the upgraded system meets the ≤ 0.001 bound; launch 1 does not.
- **Latency:** p99 is under 50 ms.

## Why: exploratory, read from the C2 calibration record
- For every system that uses the XGBoost L4 or the calibrated decision, no step-up threshold on C2 meets the friction budget. Even at threshold 1.0 the offline rate is 3.68 per 1,000, against a budget of 2.
- The calibration therefore falls back to threshold 1.0: approve unless a rule says otherwise. That switches the score-based step-up off and costs the hijacked-credentials and prompt-injection catches. The behaviour-only, decision-only and full-upgrade systems have identical E2 numbers for this reason; intent-only equals launch 1.
- **The confirmations that won't go away are rule-floor step-ups** (L2's retry and velocity rules on benign agents retrying near their limit).
  - Launch 1's logistic L4 scores these benign payments high enough that the expected-cost rule declines them. They stop counting as confirmations and count as false blocks instead (47 benign sessions on E2).
  - XGBoost scores them lower, so they stay step-ups.

  I checked this on C2 only, with a diagnostic that re-runs the C2 recording pass; E2 was not used.
- **In short:** launch 1 met the friction budget partly by wrongly declining benign customers, which is the same mechanism as X3's false-block miss. The friction-capped protocol rewards that and penalises a model that doesn't do it.

## Acceptance 1 with the upgrades on: 3 of 104 X2/X3 tests fail
These are behaviours of the upgrades, not interface breaks. They were found after the one E2 run, and fixing them would change the method, so they need a new pre-registration and a fresh E3 split.

1. **`test_l4_behavior::test_default_model_scores_new_device_abroad_above_a_familiar_session`:** the fitted XGBoost scores a new-device, abroad, new-agent payment *below* a familiar one. It is not monotone in the risk features, and the development split's attacks don't teach it that ordering: hijacked credentials are caught 0.4% of the time on E2.
2. **`test_state_store::test_firewall_decisions_are_identical_on_both_stores`** (not vacuous: it needs all three actions) and **3. `test_latency_and_sdk::test_sdk_example_in_the_package_docstring_runs`:** with the decision upgrade, the policy never approves at threshold 0. The isotonic calibrator was fitted on all C2 payments, of which 28,954 of 37,474 (77%) are fraud, because attack sessions submit many payments each. Calibrated probabilities therefore carry a benchmark base rate, not a deployment one.

## What a follow-up (X6b, new pre-registration, E3) could try
- Count rule-floor step-ups against their own budget, or fix L2's retry rule, so friction calibration measures the score.
- Fit the calibrator at a stated deployment base rate (benign-weighted).
- Give XGBoost monotone constraints on the risk features.

These are hypotheses only. None was tried on E2.

## Dry run
One dry run on throwaway seeds (7001/7002, 600 benign and 60 attacks per type) checked the pipeline. Its numbers are not results and are not reported.

## Acceptance 1 as amended (RES-REQ-11), recorded at 73e5220
Source: `results/agentguard/x6_upgrades.json`, metric `x2_x3_suites` (experiment rerun once on the clean commit
5cd7727 after merging main; seed 42; every E2 number identical to the first run, only the volatile latencies moved).
- Upgrades off (the default): the X2, X2b and X3 suites pass 105 of 105.
- Upgrades on: 102 pass, 3 fail, each recorded with its mechanism:
  1. `test_l4_behavior::test_default_model_scores_new_device_abroad_above_a_familiar_session`: XGBoost is not monotone in the risk features.
  2. `test_latency_and_sdk::test_sdk_example_in_the_package_docstring_runs` and
  3. `test_state_store::test_firewall_decisions_are_identical_on_both_stores`: the calibrated three-way decision never approves, because the isotonic calibrator carries C2's 77% fraud base rate.
- `enable_upgrades_by_default` is false, for two reasons: the pre-registered regression, and these failures.
- A test re-runs the suites live with the upgrades on and checks the failures are exactly the recorded ones; an undiagnosed failure fails the results test.
- Fixes (monotone constraints, a deployment base rate for the calibrator, rule-floor step-ups counted separately) belong to X6b on E3.
