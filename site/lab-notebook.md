# Lab notebook

Dated entries, dead ends included. They are condensed from the workers' notebooks under
[`.agents/handoff/drafts/`](https://github.com/shreyas1504/fraudsimulator/tree/main/.agents/handoff/drafts). Each date
is the day the work merged. Every number is read from the results file named in the entry.

## 2026-12-14: M1, leaky vs honest

The legacy demo copied the label into a feature, split rows at random and fitted the scaler on every row. Under that
protocol the model scores PR-AUC 1.0000 on the simulator, against 0.2916 with a time-ordered split and the scaler
fitted on training rows only. The inflation is 0.7084 (`results/lab/m1_leaky_vs_honest.json`). On ULB it is 0.2562,
with an honest PR-AUC of 0.7438 (`results/lab/m1_leaky_vs_honest_ulb.json`).

- **Dead end.** The first determinism test failed only because the two runs wrote different figure paths into the
  results envelope. The fix was the test fixture; the comparison is still the full results hash.

## 2026-12-14: M2, simulator and feature parity

The online Redis features and the offline DuckDB features agree on all 140,094 events, with 0 mismatches
(`results/lab/m2_parity.json`).

- **Dead end.** The first Hypothesis property shuffled every group of equal timestamps across the whole stream. It
  failed, correctly: moving an event past a late arrival changes what that event saw. The property now permutes only
  contiguous runs of equal timestamps.
- **Dead end.** A planted "inclusive window edge" bug would almost never show up on millisecond timestamps, so the
  check that the parity test has teeth plants a realistic bug instead: accepting events that arrive too late.

## 2026-12-14: M2b, streaming, lakehouse, Dagster

- **Surprise.** Partition skew against a global watermark. A busier partition runs ahead in event time, so on-time
  events from a quiet partition were dropped as too late. Per-partition watermarks are the real fix (ADR-017).
- **Bug found and fixed.** Per-day ingests restarted Kafka offsets at zero. Silver's watermark therefore saw earlier
  days "arrive" after later ones and quarantined most of the backfill, and every model fell back to the base rate.
  Offsets now continue across days, and a regression test covers it.
- The pipeline met every correctness criterion: duplicates removed 1.0000 of 10,171, late events recovered 1.0000 of
  3,977, malformed events quarantined 1.0000 of 193. It missed its pre-registered throughput and latency targets on a
  laptop (`results/lab/m2b_pipeline.json`).

## 2026-12-14: X1, X2, X3, the firewall and its evaluation

- **Dead end caught by a test.** An injection variant added a catalog gift card. When the user's own intent was a gift
  card, the "derailed" cart matched the intent exactly, so the attack label was wrong. A semantic test per attack type
  caught it before it became label noise in the benchmark.
- **Missed and kept as a miss.** The intent verifier flagged 0.0922 of benign carts against a bound of 0.01
  (`results/agentguard/x2_latency.json`). About half the false alarms came from the fixture generator itself: it added
  the plural after the pack-size suffix. Retuning against a frozen fixture would have made the number meaningless, so
  the fix went to a new pre-registration (X2b).
- **Bug found by a sanity check, not a test.** Benign agents were tripping the velocity rule, because a whole session's
  later payments were counted as "recent" before the next session's earlier ones. The fix was a closed time window,
  plus a regression test.
- **The north star missed.** The macro catch rate was 0.8583 against the 0.90 target. Hijacked credentials are the gap:
  0.0080 caught. Most false blocks come from cost-policy declines of benign retries near a limit
  (`results/agentguard/x3_eval.json`).

## 2026-12-14: X2b, intent verifier v2

On a fresh benign fixture, v2 lowered the false-mismatch rate from 0.0350 (the X2 verifier on the same fixture) to
0.0280. That is still almost three times the bound (`results/agentguard/x2b_intent_v2.json`).

- **What didn't work.** The general stemming rules fixed some X2 gaps and opened new ones (`Hoodies` against `Hoodie`,
  `cases` against `case`). A v3 needs its own fixture and pre-registration.

## 2026-12-14: M3, M4, M5, M6, the evidence base

- **M3.** XGBoost wins on the simulator with PR-AUC 0.8891. On ULB its edge over logistic regression is not significant
  after Holm correction (`results/lab/m3_leaderboard.json`, `results/lab/m3_leaderboard_real.json`).
- **M4.** The three-way policy costs 1872.55 USD per 10,000 payments, against 6305.89 for the best single threshold
  (`results/lab/m4_decision.json`). With conformal thresholds, the baselines are indistinguishable from conformal at
  this size. The method's value is the stated guarantee and its visible failure under drift (0.4441 at a
  two-standard-deviation shift) (`results/lab/m4_conformal.json`).
- **M5 queue, surprise.** The registered validity check against Erlang-C was too noisy at 100,000 arrivals to separate a
  correct engine from a biased one. Amendment A1 (decision D-10) fixed the check before any result was read. At
  utilisation 1.2, expected-loss ordering catches 0.4960 more fraud dollars than FIFO, relative to FIFO
  (`results/lab/m5_queue.json`).
- **M6 red-team, surprise.** Evasion saturates early: random search does about as well as local search. Retraining
  moved the threshold a lot and cost more clean PR-AUC than it bought in robustness (`results/lab/m6_redteam.json`).
- **M6 memos, caveat.** The exact-string baseline catches every false claim and rejects almost every honest paraphrase.
  The rule verifier keeps the catches (1.0000 of 300) without the false flags (0.0000 of 1,000)
  (`results/lab/m6_memos.json`).

## 2026-12-15: X6, then X6b, the lab inside the firewall

- **X6 regressed.** The upgraded firewall caught 0.8451 against launch 1's 0.8601
  (`results/agentguard/x6_upgrades.json`). The diagnosis came from the calibration split only. Launch 1 had met its
  friction budget partly by declining benign customers, which counts as a false block rather than a confirmation, and
  that rewarded a model that did so.
- **X6b, on a fresh split, improved.** The upgraded firewall reaches 0.8803 against 0.8600, a difference of 0.0203 with
  a CI from 0.0169 to 0.0240. But total confirmations were 4.5620 per 1,000 benign payments, over the limit of 2, so
  the upgrades stay off by default (`results/agentguard/x6b_upgrades_e3.json`).

## 2026-12-15: M7, serving and the app

The FastAPI service reads Redis features, and the served features matched the offline ones on all 6,631 replayed
requests (`results/serving/m7_serving.json`).

- **Surprise.** Seven committed files under `results/` are experiment artefacts, not results envelopes, and the app
  showed them as red errors. The loader now skips them and still reports a broken envelope.

## 2026-12-23: the incident replay

A schema-valid unit change (whole dollars in `amount_cents`), replayed three times through `/score`. The drift monitor
fired after 40.8 simulated minutes. Left undetected, the same bug would have cost 5351.93 USD more over 3.2 days
(`results/serving/m7_incident.json`).

- **Found while writing the postmortem.** The online store divides by a card's median amount, which whole-dollar
  values can make zero. It did not happen in the replay, and it is filed to the feature store's owner. Details are in
  the [postmortem](postmortem-unit-change.md).
