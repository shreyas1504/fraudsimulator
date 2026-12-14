# ADR-016 (draft): Pandera, not Great Expectations, for data contracts

Status: proposed (claude-b, m2b-quality)

## Context
Events need two kinds of checks: row-level business rules at ingestion (is this event plausible?) and
table-level health checks after each build (null rates, ranges, freshness, volume, label delay). Bad
rows must be quarantined, not crash the run. Everything has to run in-process at $0.

## Decision
- Ingestion: a Pandera `DataFrameSchema` (`streaming.schemas.INGEST_CONTRACT`) with 12 named,
  vectorised rules on top of the JSON Schema in contracts/. `contract_violations` returns
  row -> rule names from a lazy validation; the bronze sink writes violating rows to a quarantine
  table (bronze layout plus `reasons`) and the rest of the batch to bronze, then commits.
- Table health: plain SQL functions in `pipeline/checks` returning `CheckResult`
  (name, asset, passed, severity, observed, threshold, detail); they never raise. Dagster asset
  checks (m2b-dagster) wrap them.

## Why not Great Expectations
GX brings a data context, stores, checkpoints and a docs site; for 12 row rules and 5 table checks
that is more configuration than logic, and its row-level "which rows failed" output is clumsier to
route into a quarantine table. Pandera is a library: schemas are Python next to the code, the
failure cases carry the row index and the rule name, and it is MIT-licensed.

## Consequences
- Two layers on purpose: JSON Schema failures (not an event) go to the dead-letter topic; Pandera
  failures (a well-formed but untrustworthy event) go to quarantine, where they can be inspected and
  replayed.
- A structural mismatch (missing/extra column) raises instead of being read as "no bad rows".
- Thresholds (max amount $50k, years 2000-2100, currency and channel lists) are assumptions, kept as
  constants in `streaming/schemas.py`.
