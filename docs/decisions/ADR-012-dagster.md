# ADR-012: Dagster, not Airflow or Prefect, for the lab pipeline

- Status: accepted
- Date: 2026-12-15
- Task: m2b-dagster

## Context
The lab pipeline is a chain of data products per day: ingest, dbt silver and gold, model, scores, decisions, analyst
queue. It needs daily partitions, backfills, idempotent reruns, and data-quality checks that stop bad data from
reaching the model. It must run on a laptop for free, and in tests in-process.

## Options considered
- Apache Airflow.
- Prefect.
- Dagster software-defined assets.

## Decision
Dagster assets in `pipeline/orchestration.py` with a `DailyPartitionsDefinition` over the simulated period and one
`LabResource` for configuration. The quality checks are asset checks on `lake_tables`: the error-severity ones (null
rate, amount range, label delay) are blocking, so a failure stops the model and everything after it for that day; the
warn-severity ones (freshness, row-count anomaly) are recorded and block nothing. The day's work lives in plain
functions (`pipeline/daily.py`); Dagster only wires them, so they are testable without it. Entry points:
`make lab-backfill` (no UI) and `make lab-dagster` (`pipeline/definitions.py`).

## Why not the others
- Airflow schedules tasks, not data: no first-class partitions, asset checks or lineage between datasets, and a local
  run needs a scheduler, a webserver and a metadata database. It does appear in more job postings.
- Prefect runs Python flows well, but partitions, backfills and checks that block downstream data would be our own
  code.

## Evidence
- `pipeline/orchestration.py`, and `tests/fraudlab/m2b_dagster/test_checks_block.py`: on an ephemeral instance, a
  failing blocking check stops the downstream assets and a failing warn check does not.
- What each check means and how to respond: [the pipeline runbook](../runbooks/dagster-checks.md).

## Consequences
- One asset runs the whole dbt project instead of one Dagster asset per dbt model; simpler, and dbt keeps its own
  lineage.
- A day reads the bronze already ingested for earlier days (features need up to 30 days of history), so backfills run
  oldest first. Dependencies on earlier days are implicit, not declared.
- Reproducibility is checked on content hashes (sorted rows, canonical JSON), not file bytes.

## Revisit when
Per-model retries matter (then use one asset per dbt model), or the pipeline has to run on a shared scheduler that is
not Dagster.
