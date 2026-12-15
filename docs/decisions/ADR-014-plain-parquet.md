# ADR-014: Plain Parquet, not Iceberg or Delta Lake

- Status: accepted
- Date: 2026-12-15
- Task: m2b-lakehouse-dbt

## Context
Table formats add snapshots, schema evolution, atomic commits and time travel on top of Parquet. Our layers are rebuilt
from bronze by one batch job, have one writer, and are small.

## Options considered
- Plain Parquet directories.
- Apache Iceberg.
- Delta Lake.

## Decision
Plain Parquet directories. Silver and gold are rewritten in full on every build (delete the directory, then
`COPY ... TO`). Bronze is append-only and idempotent by file name: the streaming sink names each file after the Kafka
offset range it holds, so a replayed batch overwrites its own file instead of adding a copy
([ADR-017](ADR-017-at-least-once.md)).

## Why not the others
- Iceberg would give schema evolution and time travel, and is the upgrade path; with one writer and full rebuilds it
  adds a catalog and nothing we use.
- Delta Lake has the same benefits and the same cost, with tooling centred on Spark.

## Evidence
- `pipeline/lakehouse.py` (full rewrite of silver and gold) and `streaming/bronze_sink.py` (file names from offset
  ranges).
- A rebuild from bronze reproduces the streamed tables: `results/lab/m2b_pipeline.json#metrics.backfill_hash_match`.

## Consequences
- Readable by anything (DuckDB, pandas, pyarrow, Spark) with no catalog.
- No concurrent writers and no time travel: reproducing an old silver means re-running the build at that git SHA over
  the same bronze. Acceptable, because every result records its git SHA and data hash.
- A crash mid-export can leave a half-written silver; the next build deletes and rewrites it. Nothing should read
  during a build.

## Revisit when
There is more than one writer, builds become incremental (merges), or past versions must be queried without a rebuild.
