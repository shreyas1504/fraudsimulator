# ADR-016: Pandera, not Great Expectations, for data contracts

- Status: accepted
- Date: 2026-12-15
- Task: m2b-quality

## Context
Events need two kinds of checks: row-level business rules at ingestion (is this event plausible?) and table-level
health checks after each build (null rates, ranges, freshness, volume, label delay). Bad rows must be quarantined,
not crash the run, and everything has to run in-process for free.

## Options considered
- Pandera schemas for rows, plain SQL functions for tables.
- Great Expectations for both.
- Hand-written pandas checks only.

## Decision
- **Ingestion:** a Pandera `DataFrameSchema` (`INGEST_CONTRACT` in `streaming/schemas.py`) with named, vectorised rules
  on top of the JSON Schema in `contracts/`. The bronze sink writes rows that break a rule to a quarantine table (the
  bronze layout plus the rule names) and the rest of the batch to bronze, then commits.
- **Table health:** plain SQL functions in `pipeline/checks` that return a result (name, asset, passed, severity,
  observed, threshold, detail) and never raise. Dagster asset checks wrap them ([ADR-012](ADR-012-dagster.md)).

## Why not the others
- Great Expectations brings a data context, stores, checkpoints and a docs site; for a dozen row rules and five table
  checks that is more configuration than logic, and routing "which rows failed" into a quarantine table is clumsier.
  It would suit a team that wants hosted data docs.
- Hand-written pandas checks would work but lose the named rules and the failure cases that Pandera reports per row.

## Evidence
- `streaming/schemas.py`, `pipeline/checks` and `tests/fraudlab/m2b_quality`.
- Every malformed record and no valid record was quarantined in the benchmark:
  `results/lab/m2b_pipeline.json#metrics.malformed_quarantined` and
  `results/lab/m2b_pipeline.json#metrics.valid_records_quarantined`.

## Consequences
- Two layers on purpose: JSON Schema failures (not an event) go to the dead-letter topic; Pandera failures (a
  well-formed but untrustworthy event) go to quarantine, where they can be inspected and replayed.
- A structural mismatch (a missing or extra column) raises instead of being read as "no bad rows".
- The thresholds (a $50,000 maximum amount, the year range, the currency and channel lists) are assumptions, kept as
  constants in `streaming/schemas.py`.

## Revisit when
The number of rules or data sources grows past what one schema module can hold, or the checks need a hosted report for
people outside the repository.
