# Changelog

All notable changes. Numbers are in [`docs/launch/`](docs/launch/) and come from `results/`.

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
