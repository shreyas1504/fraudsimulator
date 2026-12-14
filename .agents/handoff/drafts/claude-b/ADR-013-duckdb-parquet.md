# ADR-013 (draft): DuckDB over Parquet for the lab lakehouse

Status: proposed (claude-b, m2b-lakehouse-dbt)

## Context
The lab needs bronze/silver/gold layers that anyone can rebuild on a laptop at $0: no warehouse account, no
cluster. The default simulator run is 140,094 events (~141k bronze rows with duplicates); M3 adds ULB (284,807)
and PaySim (~6.4M rows).

## Decision
Store every layer as plain Parquet files, Hive-partitioned by `event_date` where a layer is read by day
(bronze, silver events). Compute with DuckDB: dbt-duckdb builds silver and gold as tables in one local DuckDB
file (`<lake>/warehouse.duckdb`), and `pipeline/lakehouse.py` exports them back to Parquet. The Parquet files
are the interface; the DuckDB file is a rebuildable cache.

## Consequences
- One process, no server. The full default lake (8 models, 38 dbt tests, Parquet export) builds in seconds.
- Same engine as the offline feature store (M2 parity), so gold features can be checked for exact equality
  against `fraudlab.features.offline_features` (test: `test_gold_features_match_the_feature_definitions`).
- Single writer only. dbt-duckdb holds its DuckDB connection open in-process; the pipeline resets dbt's adapters
  after each run, and readers in the same process must open the file with the same configuration (read-write).
- Scale ceiling is one machine's disk and RAM; fine for PaySim, not for production volumes (out of scope).

## Alternatives
Postgres (a server to run, slower scans), Spark (cluster-shaped, heavy for 140k rows), Polars only (no SQL
models or dbt lineage).
