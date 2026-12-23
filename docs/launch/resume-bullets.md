# Resume bullets

Pick three to five. Every number is in a results file in this repository, and `scripts/gen_readme.py --check` fails if
one stops matching. Each bullet names its source so an interviewer can check it.

## Product and ML

- Built AgentGuard, an open-source fraud firewall for AI-agent payments: signed mandates (Ed25519), rules, an intent
  verifier and a behavioural model behind an expected-cost policy, with a hash-chained decision log that detected
  1.0000 of 1,000 tampering attempts where a plain log detected 0.0000. (`results/agentguard/x2_latency.json`)
- Pre-registered every experiment before running it and published the misses. The firewall reached a macro catch rate
  of 0.8583 against a target of 0.90, at 2.0083 human confirmations per 1,000 benign payments, and the write-up says
  so. (`results/agentguard/x3_eval.json`)
- Showed how a leaky evaluation protocol inflates fraud-model PR-AUC from 0.2916 to 1.0000 on simulated data, and by
  0.2562 on the public ULB dataset. (`results/lab/m1_leaky_vs_honest.json`,
  `results/lab/m1_leaky_vs_honest_ulb.json`)
- Designed an amount-aware approve, step-up or decline policy on calibrated probabilities that cut the simulated
  decision cost to 1872.55 USD per 10,000 payments, from 6305.89 for the best single threshold.
  (`results/lab/m4_decision.json`)
- Ran a five-model, three-dataset leaderboard with bootstrap CIs and Holm-corrected paired tests. XGBoost won on the
  simulator with PR-AUC 0.8891, and no boosted-tree claim was made where the gain was not significant.
  (`results/lab/m3_leaderboard.json`, `results/lab/m3_leaderboard_real.json`)
- Measured the label bias of a review feedback loop and corrected it with exploration and inverse-propensity weighting.
  Interval coverage rose from 0% for the naive estimate to 88.5%. (`results/lab/m5_selection_bias.json`)

## Data engineering and serving

- Built a streaming pipeline (Kafka in KRaft mode, Redis, dbt-duckdb, Pandera, Dagster) that removed 1.0000 of 10,171
  injected duplicates, recovered 1.0000 of 3,977 late events and quarantined 1.0000 of 193 malformed ones.
  (`results/lab/m2b_pipeline.json`)
- Proved online (Redis) and offline (DuckDB) features identical over 140,094 events, then served them behind a FastAPI
  scoring API with 0 feature mismatches over 6,631 requests. (`results/lab/m2_parity.json`,
  `results/serving/m7_serving.json`)
- Staged a schema-valid upstream unit change and replayed it through the scoring API. An input drift monitor caught it
  in 40.8 simulated minutes; left undetected, it would have added 5351.93 USD of cost over 3.2 days. Wrote the blameless
  postmortem. (`results/serving/m7_incident.json`)

## Engineering process

- Ran three AI coding agents in parallel on one repository with file ownership enforced by hooks and CI, tests written
  before code, a gate per task and a merge queue that re-runs the gate on the merge commit. The project stays at $0 of
  infrastructure, enforced by `make doctor`.
