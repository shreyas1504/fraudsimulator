# Runbook: lab pipeline checks and crash recovery

The checks run on `lake_tables` after every daily dbt build (`pipeline/checks`, wired in `pipeline/orchestration.py`).
A **blocking** check stops `fraud_model`, `scores`, `decisions` and `queue_sim` for that day. A **warn** check is
recorded and blocks nothing.

To rerun a day D after fixing it, run `python -m pipeline.orchestration --from D --to D`, or press "Materialize" on that
partition in `make lab-dagster`. Every asset rewrites its own day, so reruns are safe.

## null_rate (blocking)
- **Means:** a required silver column has nulls. The required columns are `event_id, event_ts, event_date, entity_id,
  device_id, merchant_id, amount_cents, currency, channel, country`, plus `card_id` on card rows and `session_id` on
  agent rows. The check's metadata names the worst column and its rate.
- **Look:** `select * from silver_events where <column> is null limit 20` in
  `data/lake/dagster/runs/D/warehouse.duckdb`, then the payloads in bronze (`event_date=D`) for the same event ids.
- **Usual causes:** a producer schema change (a field renamed or moved), or a new source without that field.
- **Fix:** fix the producer, or the extraction in `dbt/models/silver/silver_events_all.sql`. If the field is
  legitimately absent for a source, make the rule conditional (as it is for `card_id`). Then rerun D.

## amount_range (blocking)
- **Means:** an amount is outside 1 to 5,000,000 cents. Agent browse steps may be 0.
- **Look:** the offending rows and their `source`, `merchant_category` and `channel`.
- **Usual causes:** a units change (dollars instead of cents), refunds sent as negative amounts, or a test merchant.
- **Fix:** correct the producer. If a real new kind of payment exceeds $50,000, change
  `streaming.schemas.MAX_AMOUNT_CENTS` in a reviewed commit; the ingestion contract uses it too.

## label_delay (blocking)
- **Means:** a fraud label becomes available sooner than 2 days or later than 120 days after the payment, or
  `label_available_ts` is not event time plus the delay. Training could then see labels from the future.
- **Look:** `select * from gold_labels where is_fraud and (label_delay_seconds < 172800 or ...)`.
- **Usual causes:** someone changed `dbt/models/gold/gold_labels.sql` or the chargeback variables in
  `dbt/dbt_project.yml` without changing the other.
- **Fix:** never relax this check to make it pass. Fix the model and rerun every affected day, oldest first.

## freshness (warn)
- **Means:** silver's newest event is more than 6 hours (the allowed lateness) behind the newest event in bronze for
  that day.
- **Look:** compare `max(event_ts)` in `stg_bronze_events` and in `silver_events`, and count `silver_late_quarantine`
  for D.
- **Usual causes:** a partition far behind (consumer lag), events quarantined as too late, or a stalled ingest for part
  of the day.
- **Fix:** check consumer lag (`b.committed(group, topic)` against `end_offsets`) and replay bronze for D. Events
  quarantined as too late can be re-ingested deliberately after review.

## row_count_anomaly (warn)
- **Means:** a day's silver row count is more than 5 robust z-scores from the median day.
- **Look:** the daily counts in the check's metadata, the number and size of bronze files for that day, and the
  dead-letter and quarantine counts.
- **Usual causes:** a partial ingest (a crash before the end of the day), or a real traffic change (a holiday, an attack
  burst). A replayed duplicate should not cause it, because silver deduplicates by `event_id`.
- **Fix:** if bronze is short, rerun `bronze_events` for D. If traffic really changed, note it and leave the data.

## Crash during ingest (chaos-tested)
The bronze sink commits Kafka offsets only after its files are written, and writes each file atomically (a temporary
file, then a rename). After a crash, restart the same consumer group. It replays from the last commit, silver removes
the re-delivered rows by `event_id`, and leftover temporary files are deleted on start. This is tested at every stage
(before the write, mid-file, between files, before and after the commit) on the in-memory broker, and with a real
process kill on Kafka, in `tests/fraudlab/m2b_chaos`. The design is in
[ADR-017](../decisions/ADR-017-at-least-once.md).
