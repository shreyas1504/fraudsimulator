# Lab notebook: m2b-quality (draft)

No results file for this task (the card lists none); numbers are from local runs, not for the README.

## Built
- `streaming/schemas.py`: `event_frame`, `INGEST_CONTRACT` (Pandera, 12 rules: event_id_present,
  event_ts_plausible, amount_positive, amount_plausible, card_id_for_card_events, currency_supported,
  channel_known, mcc_format, country_iso2, lat_range, lon_range, ip_format), `contract_violations`.
- `streaming/bronze_sink.py`: per-row quarantine (`quarantine_root`, `stats["quarantined"]`,
  `read_quarantine`); a fully bad batch is quarantined and committed, the run continues.
- `pipeline/checks`: null_rate, amount_range, freshness (vs newest bronze event, not wall clock),
  row_count_anomaly (robust z over daily counts, scale floored at 1% of the median), label_delay;
  `run_checks`. `build_lake` reports `contract_quarantined` and `checks`.

## Local run, default simulator (seed 42), `python -m pipeline.lakehouse --memory`
0 rows quarantined by the contract; all 5 checks pass (row-count max robust z 2.1 over 14 days,
median 10,027.5 rows/day; freshness lag 0 s).

## Notes
- The simulator's largest payment is 831,381 cents; the contract cap is 5,000,000 cents.
- Freshness against the wall clock would make results depend on when you run them; it is judged
  against the newest ingested event instead. Pass `as_of` for a real-time check.
