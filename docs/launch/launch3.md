# Launch 3: the evidence base upgrades AgentGuard

Version 3.0.0. All data is simulated unless a result says `public_third_party` (ULB, PaySim); nothing here is a
production system. Every number below is read from a file in `results/` and carries its provenance (git SHA, config
hash, data hash, seed). Each experiment's criteria were pre-registered before it ran, and each `## Result` section in
[`docs/preregistration/`](../preregistration/) gives the full table.

## What shipped

- **A cross-dataset model leaderboard (M3).** Five detector families on the same time-ordered splits of the simulator,
  ULB and PaySim, with bootstrap intervals, Holm-corrected paired tests and rank stability. On the simulator XGBoost
  ranks first with PR-AUC 0.8891 (95% CI 0.8572 to 0.9187), against 0.7493 for logistic regression.
  Sources: `results/lab/m3_leaderboard.json`, `results/lab/m3_leaderboard_real.json`.
  Why boosted trees: [ADR-005](../decisions/ADR-005-gbdt-vs-deep-learning.md).
- **Calibrated three-way decisions (M4).** Approve, step up or decline by lowest expected cost, with the amount in the
  rule ([ADR-004](../decisions/ADR-004-three-way-policy.md)) and the calibrator chosen by cross-fitted Brier score
  ([ADR-003](../decisions/ADR-003-isotonic-vs-platt.md)). On the simulator it saves 4,433 USD per 10,000 payments
  against the best single threshold, with a CI above zero. Sources: `results/lab/m4_decision.json`,
  `results/lab/m4_decision_real.json`.
- **A stated false-alert budget (M4 conformal).** Class-conditional split conformal thresholds hold their budget on all
  three datasets (mean false-alert rate 0.0499 at the middle alpha on the simulator), and the pre-registered drift test
  shows the guarantee breaking (0.4441 after a 2-standard-deviation shift)
  ([ADR-008](../decisions/ADR-008-split-conformal-vs-tuned-threshold.md)). Sources: `results/lab/m4_conformal.json`,
  `results/lab/m4_conformal_real.json`.
- **Measuring fraud when labels come from our own alerts (M5).** Random exploration plus inverse-propensity weighting
  removes the bias of the naive estimate ([ADR-007](../decisions/ADR-007-exploration-ipw.md)). Source:
  `results/lab/m5_selection_bias.json`.
- **An analyst-queue simulator (M5).** A heapq discrete-event engine ([ADR-010](../decisions/ADR-010-heapq-des-vs-simpy.md)),
  validated against Erlang-C under amendment A1 (decision D-10), compares FIFO, probability and expected-loss ordering.
  Source: `results/lab/m5_queue.json`.
- **Red-teaming the detector (M6).** A constrained search attacker against the M3 winner, with adversarial retraining.
  Source: `results/lab/m6_redteam.json`.
- **Grounded investigation memos (M6).** Memos written only from a facts packet and checked by a closed-world verifier
  ([ADR-009](../decisions/ADR-009-grounded-facts-packet-verifier.md)): every planted false claim caught, and the
  embellishing writer's ungrounded memos fall from 0.311 to 0.000. Source: `results/lab/m6_memos.json`.
- **The lab's components in the firewall (X6, then X6b).** X6 put the M3 winner, the M4 policy and calibration into
  AgentGuard and measured a regression on its evaluation split (`results/agentguard/x6_upgrades.json`). X6b fixed the
  three causes under a new pre-registration on a fresh split and measured an improvement in macro catch rate of 0.0203
  (95% CI 0.0169 to 0.0240): 0.8803 with the upgrades against 0.8600 for launch 1
  (`results/agentguard/x6b_upgrades_e3.json`). The upgrades still stay off by default
  (`enable_upgrades_by_default` is false), because total friction breaks the PRD constraint; see below.
- **Decision records ADR-003 to ADR-010**, finalized from the lab owner's drafts.
- **Process.** CI checks out full history and compares against main fetched at run time. The merge queue re-runs the
  gate on the merge commit itself and lands it only if main has not moved, so a branch whose files main did not touch no
  longer has to be rebased, and nothing is merged twice.

## What did not work

These are the pre-registered thresholds that were missed. Each is also in the `## Result` section of its
pre-registration. Nothing was retuned after the fact.

- `x6b_upgrades_e3: 3b_total_friction_both`. Total human confirmations are 4.5620 per 1,000 benign payments with the
  upgrades on and 2.4331 for launch 1, against the PRD limit of 2. Most of it is the rule floor, not the score. This is
  why the upgrades stay off by default.
- `x6_upgrades: non_inferiority`, `x6_upgrades: improvement_claim` and `x6_upgrades: friction_both`. The first upgrade
  attempt caught less than launch 1 (0.8451 against 0.8601) and asked for more confirmations. X6b is the pre-registered
  follow-up on a fresh split.
- `m3_leaderboard_real: ulb.boost_beats_logreg.pass`. On ULB, XGBoost's PR-AUC gap over logistic regression is not
  significant after Holm correction, so no boosted-tree claim is made for ULB.
- `m4_decision_real: ulb.saving_positive_ci.pass`. On ULB the three-way policy's saving is positive but its CI includes
  zero: no demonstrated benefit on ULB.
- `m5_selection_bias: ipw_unbiased_and_covered.fraud_rate.pass` and
  `m5_selection_bias: ipw_unbiased_and_covered.recall.pass`. The IPW point estimates are unbiased, but their intervals
  cover the truth in 0.885 of repetitions, short of the pre-registered coverage.
- `m5_queue: overload_gain.pass`. At utilisation 1.0, expected-loss ordering catches only 1.4% more fraud dollars than
  FIFO. The gain becomes large under heavier overload (about 50% at utilisation 1.2 and 117% at 1.5), but the criterion
  covers utilisation 1.0 as well, so it is a miss.
- `m6_redteam: undefended_evasion_at_max.pass` and `m6_redteam: retraining.pass`. The constrained attacker evades on
  0.2397 of the frauds at the largest budget, below the pre-registered bar for a demonstrated problem, and adversarial
  retraining lowers evasion by only 0.0337 at a clean PR-AUC cost of 0.0272. Only 267 test frauds exist (decision D-11).

## How to reproduce

```
make setup
make doctor reproduce
python scripts/launch_gate.py --launch 3 --full
```

The ULB and PaySim parts need the two public files placed by hand and pinned in `data/manifest.json`
(`python scripts/download_data.py verify`); without them those parts are skipped and labelled.
