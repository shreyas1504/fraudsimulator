# ADR-015: dbt (dbt-duckdb) for silver and gold

- Status: accepted
- Date: 2026-12-15
- Task: m2b-lakehouse-dbt

## Context
Silver and gold are SQL transformations with rules that must stay true: one row per event id, late events in their own
day, no label visible before its chargeback. They need tests and a lineage a reader can inspect.

## Options considered
- dbt-core with the dbt-duckdb adapter.
- Plain SQL files run from Python.
- pandas transformations.
- SQLMesh.

## Decision
A dbt project in `dbt/` (dbt-core and dbt-duckdb, both Apache-2.0), run in-process by `pipeline/lakehouse.py`
(`dbt build`, and optionally `dbt docs generate`). The profile, target and log directories are set per run under the
lake root, so nothing is written into the repository, and telemetry is off. Models run from `stg_bronze_events` through
`silver_events_all` (deduplication and arrival class) to `silver_events` and `silver_late_quarantine`, then to
`gold_features`, `gold_labels`, `gold_labels_as_of` and `gold_model_inputs`, with unique, not-null, accepted-values and
range tests and a test that no label is visible before its delay.

## Why not the others
- Plain SQL files would work, but tests, lineage and docs would be our own code.
- pandas would be fine at this size, but loses the SQL a reader can audit and the dependency graph.
- SQLMesh has good ideas (virtual environments, column lineage) but a smaller community; dbt is the widely recognised
  choice.

## Evidence
- `dbt/dbt_project.yml`, `dbt/models/silver/silver_events_all.sql` and `tests/fraudlab/m2b_lakehouse_dbt` (the
  lineage in `manifest.json` is checked by a test).
- Duplicates are removed exactly in silver: `results/lab/m2b_pipeline.json#metrics.duplicates_removed`.

## Consequences
- `dbt build` runs models and tests in dependency order and stops downstream of a failure; the pipeline exports
  Parquet only when every test passed.
- dbt is a heavy dependency (about 40 packages), so it lives in the `lab` extra only.

## Revisit when
The models need column-level lineage or environments that dbt cannot provide, or the dbt-duckdb adapter stops being
maintained.
