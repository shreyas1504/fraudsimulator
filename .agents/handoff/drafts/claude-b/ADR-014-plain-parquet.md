# ADR-014 (draft): plain Parquet, not Iceberg or Delta

Status: proposed (claude-b, m2b-lakehouse-dbt)

## Context
Table formats add snapshots, schema evolution, ACID commits and time travel on top of Parquet. Our layers are
rebuilt from bronze by one batch job, have one writer, and are small.

## Decision
Plain Parquet directories. Silver and gold are rewritten in full on every build (delete the directory, then
`COPY ... TO`). Bronze is append-only and idempotent by file name: the streaming sink names each file after the
Kafka offset range it holds, so a replayed batch overwrites the same file instead of adding a copy (ADR-017).

## Consequences
- Readable by anything (DuckDB, pandas, pyarrow, Spark) with no catalog.
- No concurrent writers, no time travel: reproducing an old silver means re-running the build at that git SHA
  over the same bronze. Acceptable because every result records git SHA and data hash.
- A crash mid-export can leave a half-written silver; the next build deletes and rewrites it. Readers should not
  read during a build.

## Revisit when
More than one writer, incremental (merge) builds, or a need to query past versions without a rebuild.
