# Runbook (draft): lab pipeline asset checks

Checks run on `lake_tables` after every daily dbt build (`pipeline/checks`, wired in
`pipeline/orchestration.py`). **Blocking** checks stop `fraud_model`, `scores`, `decisions` and
`queue_sim` for that day; **warn** checks are recorded and do not block. Rerun a fixed day with
`python -m pipeline.orchestration --from D --to D` (or "Materialize" on that partition in
`make lab-dagster`); every asset rewrites its own day, so reruns are safe.

## null_rate (blocking)
- Means: a required silver column has nulls (`event_id, event_ts, event_date, entity_id, device_id,
  merchant_id, amount_cents, currency, channel, country`; `card_id` on card rows, `session_id` on
  agent rows). The metadata names the worst column and its rate.
- Look: `select * from silver_events where <column> is null limit 20` in `data/lake/dagster/runs/D/warehouse.duckdb`;
  check the payloads in bronze (`event_date=D`) for the same event ids.
- Usual causes: a producer schema change (field renamed or moved), a new source without that field.
- Fix: fix the producer or the extraction in `dbt/models/silver/silver_events_all.sql`; if the
  field is legitimately absent for a source, make the rule conditional (as for `card_id`); rerun D.

## amount_range (blocking)
- Means: amounts outside [1, 5,000,000] cents (agent browse steps may be 0).
- Look: the offending rows and their `source`, `merchant_category`, `channel`.
- Usual causes: units change (dollars vs cents), refunds sent as negative amounts, a test merchant.
- Fix: correct the producer; if a real new kind of payment exceeds $50k, change
  `streaming.schemas.MAX_AMOUNT_CENTS` in a reviewed commit (the ingestion contract uses it too).

## label_delay (blocking)
- Means: a fraud label becomes available sooner than 2 days or later than 120 days after the
  payment, or `label_available_ts` does not equal event time plus delay: training could see labels
  from the future.
- Look: `select * from gold_labels where is_fraud and (label_delay_seconds < 172800 or ...)`.
- Usual causes: someone changed `dbt/models/gold/gold_labels.sql` or the chargeback vars in
  `dbt/dbt_project.yml` without changing both.
- Fix: never relax this check to pass; fix the model, rerun every affected day (oldest first).

## freshness (warn)
- Means: silver's newest event is more than 6 h (the allowed lateness) behind the newest event in
  bronze for that day.
- Look: compare `max(event_ts)` in `stg_bronze_events` and `silver_events`; count
  `silver_late_quarantine` for D.
- Usual causes: a partition far behind (consumer lag), events quarantined as too late, a stalled
  ingest for part of the day.
- Fix: check consumer lag (`b.committed(group, topic)` vs `end_offsets`), replay bronze for D;
  quarantined too-late events can be re-ingested deliberately after review.

## row_count_anomaly (warn)
- Means: a day's silver row count is more than 5 robust z-scores from the median day.
- Look: the daily counts in the check metadata; bronze file count and size for that day; DLQ and
  quarantine counts.
- Usual causes: a partial ingest (crash before the end of the day), a duplicate replay not removed
  (should not happen: silver dedups by event_id), a real traffic change (holiday, attack burst).
- Fix: if bronze is short, rerun `bronze_events` for D; if traffic really changed, note it and
  leave the data.

## Crash during ingest (chaos-tested, m2b-chaos)
- The bronze sink commits offsets only after its files are written, and writes each file
  atomically (temp file, then rename). After a crash, restart the same consumer group: it replays
  from the last commit; re-delivered rows are removed in silver by `event_id`, leftover temp files
  are deleted on start. Verified at every stage (before write, mid-file, between files, before and
  after commit) on the fake broker and with a real process kill on Kafka
  (`tests/fraudlab/m2b_chaos`).
