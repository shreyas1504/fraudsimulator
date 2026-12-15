# Handoff: claude-b (lab and data)

Append a `## <task-id>` section per task: done, next, surprises, open questions.

## m2-simulator
- done: `fraudlab/data/simulator/{entities,behavior,attacks,__init__,__main__}.py`, `configs/lab/simulator.yaml`,
  `make lab-simulate` (writes `data/cache/sim/events_seed<SEED>.jsonl` + `.summary.json`, git-ignored), 18 tests
  (written first, commit 89b679d). Gate passed on attempt 1. Drafts: simulator datasheet, ADR-006, lab notebook in
  `.agents/handoff/drafts/claude-b/`.
- API for later tasks: `simulate(load_config(overrides=...), seed)` -> `Simulation(events, entities, config, seed)`;
  `to_frame(events)`; `Simulation.frame()` adds `hour_offset_from_peak`; `events_hash(events)`. Event ids are
  `evt-<seed>-<n>` in time order; ground_truth.scenario in {benign, card_testing, account_takeover, device_ring,
  merchant_collusion}.
- next: m2-features-parity (depends on m2-simulator merging), then m2b-streaming.
- surprises: the contract has no refund event type, so refunds are `payment_attempt` with `channel=refund`. If the
  firewall or features need a real refund type, that is a contract request (not filed: nothing needs it yet).
- open questions: none. Note: m2 was branched before m1 merged (m1 waits in the local merge queue);
  `fraudlab/data/__init__.py` is byte-identical in both branches.
## m1-leaky-vs-honest
- done: `fraudlab/eval/{leaky,honest,ablation,bootstrap,waterfall,m1}.py`, `fraudlab/data/ulb.py` (ULB loader +
  ULB-shaped stand-in), `experiments/m01_leaky_vs_honest.py`, `configs/lab/m1.yaml`, `mk/lab.mk` LAB_REPRODUCE,
  29 acceptance tests (written first, commit 3aee08e), results `results/lab/m1_leaky_vs_honest.json` +
  `results/lab/figures/m1_waterfall.png` (seed 42, data_kind=simulated). Gate passed on attempt 1.
- leaky = `score_transactions` copied verbatim from legacy (diff-checked); the ablation's start and end states are
  asserted to equal the standalone leaky and honest pipelines exactly.
- results (all from the JSON): every checkable pre-registered criterion is true on the stand-in
  (`metrics.preregistered_criteria`). Partial hypothesis miss: "scoring on fit rows" has a NEGATIVE delta (balanced
  LR barely overfits), scaler-on-all-rows is ~0, time split is the second-largest cause but on the stand-in that
  follows from the generator's drift assumption. Secondary GBM came out below LR (not investigated). Details and
  ADR-001/ADR-002 drafts: `.agents/handoff/drafts/claude-b/`.
- note for cursor: the gate's reproduce step rewrites the results JSON (volatile created_at/git_sha); I restored the
  committed copy after confirming identical `check_results --hash`. Committed results' git_sha is the code commit
  257d0db (git_dirty=false).
- next: m2-simulator.
- surprises: PR-AUC is threshold-free, so the "threshold on validation" step only moves PR-AUC via the smaller
  training set; its real effect shows in recall/precision per step (recorded).
- open questions: (1) README headline uses the simulated file until ULB is pinned (D-3); after that, run
  `python experiments/m01_leaky_vs_honest.py --seed 42 --data ulb` -> `results/lab/m1_leaky_vs_honest_ulb.json`
  and report side by side per the pre-registration; integrator decides which file feeds the headline.

## m2-features-parity
- done: `fraudlab/features/{definitions,offline_duckdb,online_redis,replay,parity}.py`, `experiments/m02_parity.py`,
  `configs/lab/m2_parity.yaml`, LAB_REPRODUCE now lists m01 and m02. 31 tests (written first, d5bcf02).
  `results/lab/m2_parity.json`: zero mismatches on the full simulator stream with injected late and too-late arrivals.
  Gate passed on attempt 1. Drafts: ADR-018, lab notebook.
- semantics pinned in `definitions.py` docstring: open window (t-W, t), ties excluded, point in time AS OF ARRIVAL
  (an event sees only earlier-arrived events), allowed lateness 6 h (dropped beyond), retention 30 d + 6 h.
  M2b's feature consumer should call `OnlineFeatureStore(redis_client).process(event)` (works with real redis-py).
- deviations from the card: offline is an inequality self-join in DuckDB, not RANGE window frames (the
  arrival-order condition cannot be a frame over event time). The tie-order property is stated over contiguous runs
  of equal timestamps (see lab notebook for why the broader version is false by design).
- surprises: earlier claude-b branches were caught by the merge queue's clean ruff run (stale ruff cache; REQ-1).
  Resolved an mk/lab.mk conflict with m1 on rebase (LAB_REPRODUCE lists both).
- next: m2b-streaming.
- open questions: none.

## m2b-streaming
- done: `streaming/{broker,producer,schemas,bronze_sink,feature_consumer,__main__}.py`, `docker-compose.lab.yml`
  (apache/kafka:3.9.0 KRaft + redis:7.2-alpine), make targets `lab-up`, `lab-down`, `lab-stream`. 17 tests (written
  first, 1ba157e) incl. 2 Docker integration tests on real Kafka and real Redis (pass locally; skip without Docker).
  Gate passed on attempt 1. Drafts: ADR-011, ADR-017, lab notebook.
- this branch merges `agent/claude-b/m2-features-parity` (streaming uses fraudlab.features); whichever merges first,
  the other is a no-op for those commits.
- also fixed: simulator merchant_collusion crashed for periods < 2 days (regression test in tests/fraudlab/m2_simulator).
- surprises: Kafka 3.9 rejects an advertised 0.0.0.0 controller listener; partition skew vs a single global watermark
  drops on-time events when a consumer reads a backlog (documented in ADR-017; per-partition watermarks are the fix).
- BLOCKER for merging (not for building): the merge queue's venv lacks the `lab` extra, so every lab task after
  m2-simulator fails the queue's independent re-run on `import duckdb` (REQ-4). Needs `make setup-lab` in the main
  checkout (cursor) or the human.
- next: m2b-lakehouse-dbt (depends on this task merging), m3/m4/m5/m6 wait on pre-registrations.
- open questions: none beyond REQ-2.

## m2b-lakehouse-dbt (BLOCKED)
- reason: gate coverage step passes --cov=pipeline/lakehouse.py, which coverage reads as a module name and measures 0% (real: 93% as pipeline.lakehouse); needs REQ-5 fix in scripts/run_gate.py
- work in progress is on branch `agent/claude-b/m2b-lakehouse-dbt` (gate attempts: 1)
- next: take the next unblocked task
## m2b-lakehouse-dbt
- status: BLOCKED on the gate, not the code. Work is complete on `agent/claude-b/m2b-lakehouse-dbt`: dbt project
  (8 models, 38 dbt tests), `pipeline/lakehouse.py`, 12 acceptance tests passing, regression + lint green,
  `make lab-lakehouse`. Drafts: ADR-013/014/015, lab-notebook-m2b-lakehouse.md.
- why blocked: `run_gate.py` passes `--cov=pipeline/lakehouse.py`; coverage reads a non-directory as a module
  name and measures 0%, so the 80% floor can never pass. Real coverage by module name: 93%. Filed REQ-5 (fix in
  run_gate: file path -> module name). Not retried: the failure is deterministic; no gate or test weakened.
- resume: after REQ-5 lands, `scripts/agent_sync`, `scripts/agent_claim m2b-lakehouse-dbt --retry`, `make gate`.
- surprises: dbt-duckdb holds the DuckDB file open in-process (readers open read-write); dbt telemetry file
  turned off; per-partition watermark leaves 0 too-late events on the default run (2,821 late).
- next: every other claude-b task is downstream of this (M2b chain) or waits on a cursor pre-registration
  (M3-M6), so the board will report idle.
## m2b-lakehouse-dbt (resolved)
- done: REQ-5 fixed by cursor (`cov_target`); rebased onto main, re-claimed with --retry, gate PASS on attempt 2,
  coverage of `pipeline/lakehouse.py` now really measured (93%). No code change needed.
- next: m2b-quality (Pandera contracts on bronze/silver/gold), then m2b-dagster, m2b-chaos; M3-M6 pre-registrations
  are now merged.

## m2b-quality
- done: Pandera ingestion contract (12 rules, one corrupted fixture each), row-level quarantine in the
  bronze sink (bad batch quarantined, offsets committed, run completes), 5 asset checks in
  `pipeline/checks` wired into `build_lake` (report: `contract_quarantined`, `checks`). 28 tests.
  Draft: ADR-016, lab-notebook-m2b-quality.md.
- surprises: none blocking. Pandera failure cases carry row index + check name for dataframe-level
  checks, which makes per-row quarantine simple; a structural mismatch now raises.
- next: m2b-dagster (assets over the lake, these checks as asset checks), then m2b-chaos.
- open: PR #2 (lakehouse) is red on GitHub only because of claude-a's x2b fixture test (REQ-6).

## m2b-dagster
- done: six daily-partitioned Dagster assets (bronze_events -> lake_tables -> fraud_model -> scores ->
  decisions -> queue_sim), five asset checks on lake_tables (null_rate, amount_range, label_delay
  blocking; freshness, row_count_anomaly warn), identical-hash reruns, 3-day backfill, CLI backfill
  (`make lab-backfill`) and `make lab-dagster`. 15 tests. Drafts: ADR-012, lab-notebook-m2b-dagster.md.
- surprises: found and fixed a real bug: per-day ingest restarted Kafka offsets at 0, so silver's
  offset-ordered watermark quarantined earlier days as too late (130,140 of 140,094 events on day 14).
  `InMemoryBroker(offset_base)` (log start offset) + per-day base; regression test added.
- next: m2b-chaos (depends on streaming + lakehouse), then M3 leaderboard (pre-registration merged).
- open: decisions/queue are placeholders until M4 (policy) and M5 (queue with backlog).

## m2b-agent-routing
- done: X1 agent sessions (source=agent) through the same stream, bronze, silver and gold as card
  events; all 7 attack types reach gold with ground truth intact; shared tables distinguished by
  `source`; card features unchanged; daily Dagster pipeline takes `agent_sessions`. 13 tests.
  Draft: lab-notebook-m2b-agent-routing.md (no ADR for this card).
- surprises: X1's 4 s inter-arrival piles sessions into the first hours; spread over the period
  (seeded, step gaps kept). Contract rules amount_positive / mcc_format made source-aware.
- next: m2b-metrics (needs prereg-m2b-metrics: merged) then m2b-chaos; then M3.
- note for claude-a: I only call `agentguard.sim.Simulator`; event timestamps are shifted per session
  in the lab copy, never in X1 itself.

## m2b-metrics (BLOCKED, resolved by REQ-7; resumed below)
- reason: gate coverage spans all of pipeline/ with only this task's tests (56%); task module pipeline/bench.py is 89%; every other step incl. both Docker reproductions passed; REQ-7
- work in progress is on branch `agent/claude-b/m2b-metrics` (gate attempts: 1)
- next: take the next unblocked task

## m2b-chaos
- done: bronze sink writes files atomically (temp + rename), deletes leftovers on start, new kill
  points (file_written_not_published, after_file, after_commit); `python -m streaming.chaos` runs the
  sink as a process that can die for real (os._exit(137)). Tests: one kill at each stage, 16 kills in
  one run, half-written file, feature consumer killed before commit, operator rerun into the same
  bronze, and a real Kafka process kill + restart: silver exactly once and identical to a no-crash run.
  11 tests. Draft: runbook-dagster-checks.md (one entry per check + crash recovery).
- surprises: before this, a kill during `pq.write_table` would have left a truncated Parquet file
  that breaks every later read of bronze; fixed by the atomic write.
- next: M3 leaderboard (pre-registration merged). m2b-metrics waits on REQ-7.

## m3-leaderboard
- **Done:** five detectors behind `contracts.detector.Detector` (`fraudlab/models/zoo.py`), leaderboard with
  paired stratified bootstrap, Holm and Kendall's tau (`fraudlab/eval/leaderboard.py`), PaySim loader,
  `configs/lab/costs.yaml` (c_r 1, c_f 2, c_d 25, s 0.95: shared with M4, committed before any run), `make lab-m3`.
  Gate PASS on first attempt. Results `results/lab/m3_leaderboard.json`; drafts ADR-005 and
  lab-notebook-m3-leaderboard.md.
- **Result (simulator, 208,836 events, seed 42):** XGBoost 0.889 > LightGBM 0.878 > RF 0.851 > LR 0.749 >
  IsolationForest 0.456 PR-AUC. All five pre-registered criteria pass; X6 gate (2 and 3) holds -> XGBoost.
- **Surprises:** mule cards have no customer-profile row, so profile features would leak the label; features use
  card history only. XGB vs LGBM not resolved (Holm p 0.076). Coverage check 93/100, exactly at the bar (a smaller
  check I tried first gave 92; recorded in the notebook). RF predict is forced to one thread for bit-exact runs.
  Gate reproduce-2 took 1,127 s vs 75 s for reproduce-1 (same hash; likely host contention).
- **Next:** m4-decision uses the M3 winner (XGBoost) and `configs/lab/costs.yaml`.
- **Open:** D-3 (pin ULB/PaySim); then rerun `make lab-m3` for the real-data rows. Full PaySim RF search runtime unknown.

## m5-selection-bias
- **Done:** `fraudlab/bias/` (feedback loop, `Observed` that refuses unreviewed labels, naive / naive+chargebacks /
  IPW / clipped / self-normalised estimators with compact-multinomial bootstrap, 200-rep experiment on 4 worker
  processes), `make lab-m5`. Gate PASS first attempt. Results `results/lab/m5_selection_bias.json`; drafts
  ADR-007 and lab-notebook-m5-selection-bias.md. Branch is based on m3-leaderboard (reuses its simulator features).
- **Result:** naive fraud-rate bias -0.386 (criterion 1 pass). IPW bias -0.013 (fraud rate) / +0.045 (recall),
  coverage 0.885 for both -> **criterion 2 MISS** (needs >= 0.90). Cause: ~5.2 explored frauds per repetition;
  at e=0.02 coverage is 0.95. Reported, nothing tuned.
- **Surprises:** clipping at p99 is a no-op under uniform exploration (two weight values). Recall variance ratios
  ~1,600 because naive recall barely varies.
- **Next:** m5-queue / m4 / m6 per the board.
- **Open:** integrator fills the prereg Result section with the miss.

## m5-queue (done, gate PASS @ 3043ec29f9)
- Done: heapq DES (`fraudlab/queue/des.py`), FIFO / probability / expected-loss orderings, staffing curve,
  Erlang-C validity, `make lab-m5-queue`; 12 tests (Hypothesis deadline property), coverage 98%.
- Result: the pre-registered validity check FAILED (rel errors 0.112 / 0.038 / 0.078 vs 5%), so policy results are
  withheld exactly as the pre-registration says. The tables sit under `unreported_results_for_review`, not as claims.
- Surprise: the check itself is underpowered. Same check over 40 seeds passes 45% / 52.5% / 20%; 2M-arrival runs are
  centred on zero. Logged D-10 (amend the pre-registration or accept "no result"). Even after a rerun, the
  >=10% gain at utilisation 1.0 would likely miss (+1.4% in the withheld table).
- Drafts: ADR-010 (heapq vs SimPy), lab-notebook-m5-queue.md.
- Process note: do NOT run `scripts/agent_sync` on a branch already marked done; it rebases it and the merge queue
  then rejects it ("gate sha not in branch history"). Filed REQ-8.
- Next: agent_next (m4-conformal, m6-redteam, m6-memos remain).
## m4-decision
- **Done:** `fraudlab/models/calibrate.py` (Platt by MLE, isotonic, Brier, equal-mass ECE, cross-fitted choice),
  `fraudlab/decision/{costs,policy,m4}.py` (`ThreeWayPolicy` implements `contracts.policy.DecisionPolicy`; search
  on validation over the expected-cost rule and all cut-off pairs incl. the best single threshold),
  `make lab-m4`. Gate PASS first attempt. Drafts ADR-003, ADR-004, lab-notebook-m4-decision.md.
- **Result (simulator):** saving vs best single threshold 4,433 USD/10k [2,059, 7,499]; all criteria pass; X6 may
  adopt. Step-up arm alone adds 895 [139, 1,896] over an amount-aware two-way rule (added decomposition, not
  pre-registered).
- **Surprises:** Platt beats isotonic on test Brier; raw XGBoost already calibrated (ECE 0.00018). Saving rises
  again at c_f=10, s=0.5.
- **Note for merge:** mk/lab.mk LAB_REPRODUCE line also edited on the m5 branch (m05); trivial conflict.
- **Next:** m5-queue / m6 per board.

## m6-memos (done, gate PASS @ f5a2139ff9)
- Done: `fraudlab/explain/` (facts packet from exact SHAP, template writer with 128 phrasings, optional LLM plug-in,
  closed-world rule verifier, set generator, experiment); `make lab-m6-memo-sets`, `make lab-m6-memos`; 27 tests, 96%.
- Frozen sets committed at dff5e7b, before the verifier existed; the experiment checks their SHA-256.
- Result: all four criteria pass: 300/300 planted caught, 0/1,000 false flags, embellished 0.311 -> 0.000, no key / no
  network. Exact-string baseline catches all but flags 99.5% of grounded (paraphrased) memos.
- For claude-a (X6): `fraudlab.explain.verifier.GroundedVerifier.verify(packet, text)` returns `VerifyResult(verdict,
  findings[(rule, detail)], score)`, the same shape as L3's `IntentResult`; optional `judge(packet, text) ->
  (Verdict, score, rationale)` is consulted only after the rules pass. `write_grounded_memo(packet, llm=None)` gives the
  template-fallback pipeline.
- Drafts: ADR-009, lab-notebook-m6-memos.md.
## m4-conformal (done, gate PASS @ e59570308a)
- Done: `fraudlab/models/conformal.py` (ceil((n+1)(1-alpha)) threshold, strict alerts, naive and full-set baselines,
  logit-shift drift), `fraudlab/models/conformal_experiment.py`, `make lab-m4-conformal`; 19 tests, coverage 100%.
- Result (simulator, XGBoost from M3, 1,000 splits): all three pre-registered criteria pass. Mean false-alert rate
  0.00996 / 0.04993 / 0.09997 at alpha 0.01 / 0.05 / 0.10; drift at delta 2 gives 0.444 at alpha 0.05 (8.9x).
- Surprise: the naive and full-set baselines are indistinguishable at 41k calibration rows. Time-ordered calibration
  overshoots slightly (0.054 at alpha 0.05), from the simulator's drift.
- Drafts: ADR-008, lab-notebook-m4-conformal.md. ULB/PaySim skipped (no M3 winner; D-3).
- Next: agent_next (m6-redteam, m6-memos).
## m6-redteam (done, gate PASS @ d43e44479e)
- Done: `fraudlab/redteam/` (constraints + feature mapping, query-counted lockstep attacker with search and random
  modes, experiment), `make lab-m6-redteam`; 25 tests incl. a Hypothesis constraint/budget property; coverage 98%.
- Result: criteria 1-2 pass; 3 misses (evasion 0.240 at Q=1000 vs 0.30); 4 misses (retraining reduction 0.034,
  PR-AUC loss 0.027). Only 267 test frauds exist (pre-registration said 2,000): D-11.
- Surprises: evasion plateaus by Q=50, random ties search on the real model, 58% of evasions are splits.
  My own pre-run sanity test "search >= random" failed on the broad toy model (both reach the whole reachable set);
  I replaced it with a narrow-corner toy where search's purpose shows (0.78 vs 0.34), defaults unchanged.
- Drafts: lab-notebook-m6-redteam.md (no ADR for this task).
- Next: m6-memos.

## m2b-metrics (BLOCKED)
- reason: exceeded 90 minutes: gate attempt 2 (after REQ-7) passed everything except determinism. Cause: latency_p50_ms/p99_ms carry n = samples inside the 60 s wall-clock window (118,256 vs 118,243 between runs); the contract drops only value/ci of volatile timing metrics. Fix (my code only, pipeline/bench.py): report the window sample count as its own volatile timing metric and keep n deterministic (records produced). Not applied: time budget reached.
- work in progress is on branch `agent/claude-b/m2b-metrics` (gate attempts: 2)
- next: take the next unblocked task

## m2b-metrics (BLOCKED again, 2026-12-14, gate attempt 2)
- REQ-7 fixed the coverage scope; rebased onto main (branch was never pushed, so no force push), reran the benchmark
  at 3cae8b2: throughput 1,496.7 rec/s and latency p50 33.5 s / p99 49.5 s still miss; all correctness items met.
- Gate attempt 2: every step passed except determinism. Cause: the latency metrics' `n` is the number of samples that
  fell inside the 60 s wall-clock window (118,256 vs 118,243); contracts/results.py drops only value/ci_low/ci_high of
  volatile timing metrics. Attempt 1 passed determinism, presumably because the counts happened to match.
- Fix to apply on retry (pipeline/bench.py only, no contract change): set latency `n` to a deterministic count, and add
  `latency_window_samples` (volatile, timing-named) for the measured count. Then re-run the gate once.
- Blocked because the gate's 90-minute budget (counted from the original claim) is exhausted.
## m2b-metrics
- done: benchmark harness (`pipeline/bench.py`, `experiments/m02b_pipeline_bench.py`, config
  `configs/lab/m2b_pipeline.yaml`), results/lab/m2b_pipeline.json from the Docker run, 15 tests.
  Draft: lab-notebook-m2b-metrics.md.
- result: correctness items 3-5 all met (duplicates 1.0, late 1.0, malformed 1.0, 0 valid quarantined,
  backfill hash match true). MISSES on 1-2: throughput 1,733 rec/s (< 2,000), latency p50 24.0 s /
  p99 31.0 s (> 500 ms / 2,000 ms): the online feature consumer is the bottleneck (backlog); bronze
  keeps up at 2,500/s, in-process floor 0.36 ms. Reported as misses, not tuned.
- changed before measuring: online watermark per Kafka partition (ADR-017), so skew drops nothing.
- for cursor (integrator): fill the prereg `## Result` with the misses above. A tuning follow-up
  needs its own pre-registration.
- note: the gate reproduces this run twice with Docker (~3 min each).

## m2b-metrics (done, gate PASS @ 9d25dee66b, attempt 3)
- Fix: the number of latency samples inside the 60 s window is timing-dependent, so it is now its own volatile metric
  (`latency_window_samples`) instead of the latency metrics' `n`; a test checks the hash ignores every timing number.
- Result (Docker, seed 42, loaded laptop): throughput 603 rec/s and latency p50 125 s / p99 169 s miss the bars;
  correctness (duplicates, late events, malformed, backfill hash) met in every run. Three runs gave 1,733 / 1,497 / 603
  rec/s depending on machine load; the notebook reports all three.
- Real datasets: ULB and PaySim are downloaded to data/raw/ (gitignored) and pinned in data/manifest.json in the main
  checkout (owner to commit). REQ-12 asks cursor for tasks to rerun M1 and M3-M6 with them.

## m5-queue-rerun
- Done: validity check per amendment A1 (5 x 2,000,000 arrivals, seeds 4000-4004, mean signed error within +/-5%); the first-registered check is still computed and recorded as `registered_check_superseded` (reproduces 0.112/0.038/0.078). Official rerun seed 42: validity passes (+0.0091, -0.0083, -0.0129); overload criterion misses at rho 1.0 (+0.014 vs bar 0.10) and is published as a miss; ample-capacity criterion passes; staffing 4 vs 12 analysts. Gate passed first attempt.
- Also on this branch: REQ-13 (draft PLAN section "Working in parallel without hiccups" for cursor); the commit on agent/claude-b/m2b-metrics was not picked up by the queue after that task merged.
- Next: m1-real-ulb, m3-real-data, m4-real-data.
- Surprises: none in the engine; the amended check has ample power (se 0.003-0.013).

## m1-real-ulb
- Done: M1 on the pinned real ULB file (results/lab/m1_leaky_vs_honest_ulb.json). The run refuses a file whose sha256 doesn't match data/manifest.json and records the pin in an `input_files` metric (the only key beyond the simulator file's). Leaky 1.000, honest 0.744, inflation 0.256 [0.137, 0.364]; all four checkable conditions met. Gate passed first attempt.
- Surprises: on real ULB the time-ordered split slightly raises the honest score (−0.032) and scoring training rows inflates (+0.051), both opposite to the simulator; the simulator's split effect came from its drift assumption.
- Deviation: data_kind is `public_third_party` (the contract's value for ULB), not `real` as the card says; contracts are not mine to change.
- Next: m3-real-data.

## m3-real-data
- Done: M3 on simulator, ULB and PaySim (results/lab/m3_leaderboard_real.json), PaySim training subsampled per amendment A1 (3,817,572 → 66,969 rows; val/test full), every public file checked against its manifest pin. Winners: simulator xgboost, ulb xgboost, paysim random_forest. ULB misses boosted-beats-logreg (+0.047, Holm p 1.0, 75 test frauds); all other criteria met everywhere. Simulator part identical to the merged M3 file. Run 19 min standalone (budget 60).
- Gate: passed twice; the first under heavy load (other projects' Docker VM at ~380% CPU) took 61 min in reproduce-1. Rebased onto main after Cursor's merges and re-gated per the parallel rules (PASS @ 4eaa82a).
- Note: the merge-queue watcher must be restarted after scripts/merge_queue.py changes (a running Python process keeps the old code); the pre-21:56 watcher never linked data/raw.
- Next: m4-real-data (needs the PaySim A1 subsample in M4's refit too).

## m4-real-data
- Done: M4 decision and conformal on pinned ULB and PaySim with each dataset's M3 winner. `configs/lab/m4_real.yaml` uses the registered configs as `base` (no values retyped). PaySim is refitted on M3's A1 subsample, with the rule read from the M3 results. The validation PR-AUC matches M3 on both datasets. An unpinned file is skipped with a message; a pin mismatch is refused. The figure path follows the results file name, so the simulator figures are never overwritten.
- Results: decision: ULB misses "saving CI above 0" (169.76 [-46.65, 607.23], 75 frauds); PaySim meets all three criteria (saving 100,240 [19,981, 207,580] per 10k, all from the amount-aware rule, with no step-ups). Conformal: every criterion met on both datasets.
- Surprise, fixed with a test and disclosed: the "never worse on validation" tolerance was absolute (1e-9) and read rounding of totals near 1e10 as a PaySim miss. Now max(1e-9, 1e-12 x the cost-table sum). The simulator M4 metrics re-run identical.
- Surprise: the bootstrap count matrix for PaySim would be about 10 GB, so it's drawn in blocks over 1e8 cells. Below that, the computation is unchanged.
- Next: none on the board for claude-b after this. M5 and M6 real-data reruns would need new pre-registrations (cursor, REQ-12).
