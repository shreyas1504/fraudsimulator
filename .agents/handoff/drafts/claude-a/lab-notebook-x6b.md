# Lab notebook: x6b-upgrades-e3

Pre-registration: `docs/preregistration/x6b-upgrades-e3.md`. Results: `results/agentguard/x6b_upgrades_e3.json`, one run at
`7bf6138` (clean, seed 42). The C3/E3 manifest (`results/agentguard/x6b_upgrades_e3/splits_manifest.json`, seeds 9101/9102)
was committed at `66b81ec`, before any upgrade code changed; a test checks that order from git history.

## What was built
- **Fix A** (`agentguard/decision.py`, `agentguard/bench/evaluate.py`): a step-up forced by an L1-L3 rule is labelled `rule_floor`
  in the reason trace. `calibrate(rule_floor_separate=True)` picks the lowest threshold within 2 *score* confirmations per 1,000
  benign payments on C3. `confirmation_split` reports rule floor + score = total.
- **Fix B** (`agentguard/decision.py`): `base_rate_weights` (each session weighs 1, attack sessions 30% of the total weight) and
  `fit_weighted_isotonic`. On C3 the weighted attack share is 0.30, where the payments are 77.5% fraud unweighted.
- **Fix C** (`agentguard/layers/l4_behavior.py`): +1 monotone constraint on all 12 L4 features (signs of `DEFAULT_WEIGHTS`). The
  lab's `XGBoostDetector` accepts only its M3 search space, so a subclass adds the constraint to the classifier it builds;
  every other setting is the lab's.
- Defaults unchanged: all 232 earlier `tests/agentguard` tests pass with the upgrades off.

## Result on E3 (used once)
| | launch 1 (fix A) | upgraded | launch 1, X3 rule |
| --- | --- | --- | --- |
| Macro catch rate | 0.8600 [0.8589, 0.8613] | 0.8803 [0.8769, 0.8836] | 0.8583 [0.8576, 0.8591] |
| Hijacked credentials caught | 0.020 | 0.162 | 0.008 |
| Rule-floor confirmations / 1,000 benign | 2.281 [1.221, 3.581] | 4.106 [2.581, 5.981] | 2.433 |
| Score confirmations / 1,000 benign | 0.152 [0.000, 0.462] | 0.456 [0.000, 1.058] | 0.000 |
| Total confirmations / 1,000 benign | 2.433 [1.372, 3.770] | 4.562 [3.030, 6.574] | 2.433 |
| False-block rate (benign sessions) | 0.0090 (45) | 0.0000 (0) | 0.0078 (39) |

Paired difference (upgraded - launch 1): **+0.0203 [+0.0169, +0.0240]**.

| # | Criterion | Verdict |
| --- | --- | --- |
| 1 | Non-inferiority (CI low >= -0.01) | met |
| 2 | Improvement (point >= +0.02, CI low > 0) | met: improvement claimed |
| 3a | Score confirmations <= 2 / 1,000, both systems | met |
| 3b | Total confirmations <= 2 / 1,000, both systems | **missed** (4.56 upgraded, 2.43 launch 1) |
| 4 | p99 < 50 ms with the upgrades on | met (1.2 ms; volatile, outside the results hash) |
| 5 | False blocks <= 0.001, upgraded | met (0) |

**Overall: missed**, because of 3b alone. As the pre-registration's "What would count as a miss" says, this is a miss of the PRD friction
constraint caused by the rule floor. The rule-floor rate on E3 is 4.11 per 1,000 for the upgraded system and 2.28 for launch 1. The
L2 rules were not changed. The upgrades stay off by default (`enable_upgrades_by_default` false).

## Why
- **The gain is all hijacked credentials** (0.020 to 0.162). Every other attack type is caught at 1.000 by both systems.
  Held-out variants of hijacked credentials: 0.199 upgraded, 0.002 launch 1.
- **Consistent with the X6 mechanism.** The upgraded system has 1.8 more rule-floor confirmations per 1,000 than launch 1, and
  0 false blocks against launch 1's 45. In X6 (diagnosed on C2) launch 1's logistic L4 scored rule-floor step-ups high enough
  for the cost rule to decline them, which turns confirmations into false blocks. These E3 numbers fit that, but I did not
  re-diagnose it on E3: E3 is for measurement only. Fix A stops
  that from driving the threshold choice, which is what turned X6's regression into this improvement. It cannot remove the
  rule floor, which only an L2 change could do.
- **Three-way choice.** On C3, M4's search, run as in X6 on unweighted C3 payments that are 77% fraud, picked the cut-off pair
  (step up at calibrated p >= 0, decline at p >= 1). So the friction gate on the raw score (0.970) decides approve versus step-up,
  and only the top calibrated scores decline. That inconsistency (calibrator at 30%, three-way choice at 77%) was fixed by the
  pre-registration and is not changed here. A later pre-registration could weight the three-way search the same way.

## Acceptance 3: suites with the upgrades on
Off: 105 of 105 pass. On: 93 pass and 12 fail, all in `tests/agentguard/x2_firewall`, each recorded with its mechanism. All three
X6 failures still fail. I diagnosed them from a `--prepare-only` run (development split and C3 only; E3 never generated).
- **11 of 12: the overlay carries the upgrades but not the calibrated friction gate.** As in X6, that is by design. The tests
  therefore run at the default gate of 0, where the cut-off pair steps up every payment that no rule declines, and every test
  that expects an approval fails.
- **The L4 ordering test also fails on its own terms.** The monotone XGBoost scores the new-device, abroad payment exactly as it
  scores the familiar one (0.1104). The constraint forbids a lower score, but the dev-fitted trees do not split there, and the
  test needs a strictly higher score.

I did not change the overlay design after seeing these failures; doing so would only change what is disclosed.

## For the integrator
- Fill the pre-registration's `## Result` from the tables above.
- The overall verdict leaves out criterion 4 (latency), because the parallel rules keep wall-clock-dependent values out of the
  results hash. Latency is reported in `latency_criterion` (volatile) and is met by a wide margin. The pre-registration lists
  criterion 4 in the overall verdict, so this is a reporting difference worth stating in the Result.
- A follow-up would need its own pre-registration and split, either the L2 rule floor (the remaining blocker for the PRD
  friction constraint) or the three-way search weighted at the deployment base rate.
