# ADR-012 (draft): Dagster, not Airflow or Prefect, for the lab pipeline

Status: proposed (claude-b, m2b-dagster)

## Context
The lab pipeline is a chain of data products per day: ingest -> dbt silver/gold -> model -> scores ->
decisions -> analyst queue. We need daily partitions, backfills, idempotent reruns, data-quality checks
that stop bad data from reaching the model, and it must run on a laptop at $0 (and in tests, in-process).

## Decision
Dagster 1.13 software-defined assets (`pipeline/orchestration.py`), `DailyPartitionsDefinition` over the
simulated period, one `LabResource` for configuration. The quality checks from m2b-quality are asset
checks on `lake_tables`: error-severity ones (null rate, amount range, label delay) are `blocking`, so a
failure stops the model and everything after it in that run; warn-severity ones (freshness, row-count
anomaly) are recorded and do not block. The day's work lives in plain functions (`pipeline/daily.py`);
Dagster only wires them, so they are unit-testable without it.

Entry points: `make lab-backfill` (no UI; `python -m pipeline.orchestration`), `make lab-dagster`
(`dagster dev -m pipeline.definitions`). Tests use `dg.materialize` on an ephemeral instance.

## Why not Airflow or Prefect
- Airflow schedules tasks, not data: no first-class partitions-as-data, asset checks or lineage between
  datasets; local runs need a scheduler, webserver and metadata database.
- Prefect runs Python flows well, but partitions, backfills and checks that block downstream data would
  be our own code.
- Dagster gives partitioned assets, backfills, blocking checks and an in-process test API out of the box.

## Consequences
- One asset runs the whole dbt project (via `build_lake`) instead of one Dagster asset per dbt model
  (dagster-dbt); simpler, and dbt's own lineage is in its docs. Revisit if per-model retries matter.
- A day reads the bronze already ingested for earlier days (features need up to 30 days of history), so
  backfill oldest first. Partition dependencies on earlier days are implicit, not declared.
- Reproducibility is checked on content hashes (sorted rows, canonical JSON), not file bytes.
