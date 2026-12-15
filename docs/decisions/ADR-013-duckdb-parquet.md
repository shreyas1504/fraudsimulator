# ADR-013: DuckDB over Parquet for the lab lakehouse

- Status: accepted
- Date: 2026-12-15
- Task: m2b-lakehouse-dbt

## Context
The lab needs bronze, silver and gold layers that anyone can rebuild on a laptop for free: no warehouse account and no
cluster. The default simulator run is about 140,000 events; M3 adds ULB (284,807 rows) and PaySim (about 6.4 million).

## Options considered
- DuckDB computing over Parquet files.
- Postgres.
- Apache Spark.
- Polars only.

## Decision
Every layer is stored as plain Parquet, Hive-partitioned by `event_date` where a layer is read by day (bronze, silver
events). DuckDB does the computing: dbt-duckdb builds silver and gold as tables in one local DuckDB file
(`<lake>/warehouse.duckdb`), and `pipeline/lakehouse.py` exports them back to Parquet. The Parquet files are the
interface; the DuckDB file is a rebuildable cache.

## Why not the others
- Postgres is a server to run and scans slower for this workload; it would be right for many concurrent writers.
- Spark is built for clusters and heavy for this size; it is the choice past about 100 GB.
- Polars alone is fast, but has no SQL models or dbt lineage.

## Evidence
- `pipeline/lakehouse.py` and `tests/fraudlab/m2b_lakehouse_dbt` (gold features equal the feature definitions,
  checked row for row).
- The backfill rebuilt from bronze matches the streamed tables: `results/lab/m2b_pipeline.json#metrics.backfill_hash_match`.

## Consequences
- One process and no server; the default lake builds in seconds.
- It is the same engine as the offline feature store (M2), so gold features can be checked for exact equality.
- Single writer only. dbt-duckdb keeps its connection open in-process, so the pipeline resets dbt's adapters after each
  run, and readers in the same process must open the file with the same configuration.
- The ceiling is one machine's disk and memory: fine for PaySim, not for production volumes (out of scope).

## Revisit when
The data outgrows one machine, or more than one process has to write the lake at the same time.
