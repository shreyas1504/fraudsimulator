# Lab notebook: m2b-lakehouse-dbt (draft)

No results file for this task (the card lists none); numbers below are from local runs and are not for the README.

## What was built
- `dbt/`: 8 models, 38 tests, custom `in_range` generic test, singular `assert_no_label_before_delay`.
- `pipeline/lakehouse.py`: `write_bronze` (simulator -> in-memory topic with faults -> streaming bronze sink),
  `build_lake` (dbt build [+ docs], report, Parquet export), `connect`, CLI `python -m pipeline.lakehouse`,
  `make lab-lakehouse`.

## Semantics chosen
- Dedup keeps the earliest delivery of an event id (lowest offset in its partition).
- Watermark is per Kafka partition, the running max event time over offset order, before this record. Late =
  behind it; too late = more than 6 h (the M2 allowed lateness) behind it -> `silver_late_quarantine`, kept,
  never fed to features. Per-partition watermarks avoid the cross-partition skew drops seen in ADR-017.
- `event_date` comes from event time, so late events land in the day they happened.
- Chargeback delay for fraud: 2 days + Exponential(mean 18 days), capped at 120 days, drawn from md5(event_id)
  (deterministic, no RNG state). Benign labels are only known when the 120-day window closes. Assumption, not
  calibrated to real chargeback data; recorded here and in the dbt vars.
- Gold features are recomputed over silver in event-time order and equal `offline_features` on the time-sorted
  events exactly (test).

## Local run, default simulator config (seed 42), `python -m pipeline.lakehouse --memory --docs`
bronze 140,794 rows; silver 140,094 (= simulator events); duplicates removed 700; late 2,821; too late 0;
dbt 8 models, 38 tests, 0 failures.

## Surprises
- dbt-duckdb keeps the DuckDB file open in-process; a later read-only connect in the same process fails with
  "different configuration". `reset_adapters()` after each invoke is not enough; readers open read-write.
- dbt writes `dbt/.user.yml` (anonymous id) unless usage stats are off; turned off in the project flags.
- The gate's `--cov=pipeline/lakehouse.py` measures nothing (REQ-5).
