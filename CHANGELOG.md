# Changelog

All notable changes. Numbers are in [`docs/launch/`](docs/launch/) and come from `results/`.

## [4.0.0] - launch 4

### Added
- The write-up as a static site (`site/`, mkdocs): the story, a results page rendered from `results/` at build time,
  a model card, the simulator datasheet, a threat model, the lab notebook, a glossary and reproduction steps.
- The scoring service (M7): FastAPI `/score` on Redis online features with the M4 policy, docker-compose, and a latency
  benchmark that includes the feature lookup.
- The five lab pages in the app, and deploy files for Streamlit Community Cloud and a Hugging Face Space.
- One simulated incident (a schema-valid unit change upstream), replayed through `/score` with an input drift monitor,
  and its blameless postmortem.
- An offline link checker, site numbers traced like the README's, resume bullets and a 3-minute video script.
- Decision records ADR-019 and ADR-020.
- CI runs `make reproduce` as parallel jobs, so the slowest experiment no longer sets the time limit for all of them.

### Known problems
- The pre-registered misses of launches 1 to 3 stand; launch 4 adds no new pre-registered experiment. Details:
  [`docs/launch/launch4.md`](docs/launch/launch4.md).

## [3.0.0] - launch 3

### Added
- The cross-dataset model leaderboard on the simulator, ULB and PaySim (M3).
- Calibrated three-way expected-cost decisions (M4) and class-conditional split conformal false-alert thresholds with
  a drift demonstration (M4 conformal).
- Random exploration with IPW estimators of fraud rate and recall (M5), and the analyst-queue simulator with its
  staffing curve (M5).
- The constrained red-team attacker with adversarial retraining, and grounded investigation memos with a rule verifier
  (M6).
- The lab's model, policy and calibration inside AgentGuard behind a flag (X6), fixed and re-measured on a fresh split
  (X6b); the upgrades stay off by default.
- Decision records ADR-003 to ADR-010.
- Process: CI uses full history and compares with main at run time; the merge queue gates the merge commit and lands it
  only if main has not moved.

### Known problems
- X6b's total friction is above the PRD limit, and X6 regressed; M3 and M4 show no demonstrated benefit on ULB; IPW
  coverage, the queue's gain at utilisation 1.0 and both red-team bars fell short. Details:
  [`docs/launch/launch3.md`](docs/launch/launch3.md).

## [2.0.0] - launch 2

### Added
- A card-payment simulator and velocity features defined once, computed online (Redis) and offline (DuckDB), with a
  parity replay (M2).
- The streaming pipeline: Apache Kafka (KRaft) and Redis, bronze, dbt-duckdb silver and gold as Parquet, a Pandera
  ingestion contract with quarantine, table checks, and Dagster assets with partitions, backfills and blocking checks
  (M2b). Agent sessions flow through the same pipeline.
- One chaos test (consumer killed mid-batch, silver stays exactly once), the pipeline benchmark, and the pipeline
  runbook ([`docs/runbooks/dagster-checks.md`](docs/runbooks/dagster-checks.md)).
- AP2, x402 and ACP adapters onto the canonical mandate (X5).
- Decision records ADR-011 to ADR-018.
- Process: branches are brought up to date with main before each gate, only the merge queue merges, pre-registration
  amendments are a recorded section, and single-file coverage is measured by path.

### Known problems
- The pipeline benchmark missed both timing bars (throughput and end-to-end latency); every correctness requirement
  was met. Details: [`docs/launch/launch2.md`](docs/launch/launch2.md).

## [1.0.0] - launch 1

### Added
- The leaky-versus-honest fraud-model result, with a one-change-at-a-time ablation (M1).
- AgentGuard: signed mandates (L1), policy rules (L2), intent verification (L3), behavioural model (L4), a cost-based
  decision and a hash-chained decision log (X2, X2b).
- AgentPay-Bench: simulator, three splits, seven attack types, held-out variants, an adaptive attacker (X1, X3).
- Agent Arena page, benchmark packaging and the integration adapters (X4, X5).
- Pre-registrations for every launch-1 experiment, written before the run, with filled-in results.
- Architecture decision records and the launch go/no-go script (`scripts/launch_gate.py`).

### Known problems
- The north-star catch rate, the false-block bound, the intent false-mismatch bound and the adaptive hardening
  condition were missed. Details: [`docs/launch/launch1.md`](docs/launch/launch1.md).
- M1 ran on a synthetic stand-in; the run on the real ULB data is pending.
