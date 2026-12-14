# ADR-015 (draft): dbt (dbt-duckdb) for silver and gold

Status: proposed (claude-b, m2b-lakehouse-dbt)

## Context
Silver and gold are SQL transformations with rules that must stay true: one row per event id, late events in
their own day, no label before its chargeback. They need tests and a lineage readers can inspect.

## Decision
A dbt project in `dbt/` (dbt-core 1.12, dbt-duckdb 1.11, both Apache-2.0), run in-process by
`pipeline/lakehouse.py` via `dbtRunner` (`dbt build`, optionally `dbt docs generate`). Profile path, target and
log directories are set per run under the lake root, so nothing is written into the repo. Telemetry is off.

Models: `stg_bronze_events` (view over bronze Parquet) -> `silver_events_all` (dedup + arrival class) ->
`silver_events` / `silver_late_quarantine` -> `gold_features`, `gold_labels` -> `gold_labels_as_of`,
`gold_model_inputs`. 38 tests: unique, not_null, accepted_values, a custom generic `in_range` test, and a
singular test that no label is visible before its delay.

## Consequences
- `dbt build` runs models and tests in dependency order and stops downstream of a failure; the pipeline exports
  Parquet only when every test passed.
- Lineage is in `manifest.json` (checked by a test) and browsable with `dbt docs serve --target-path <lake>/dbt/target`.
- dbt is a heavy dependency (~40 packages); it lives in the `lab` extra only.

## Alternatives
Plain SQL files run from Python (no tests or lineage for free), SQLMesh (smaller community; dbt is the
interviewer-recognisable choice).
