# Lab notebook: m2b-dagster (draft)

No results file for this task (the card lists none); numbers are from a local run, not for the README.

## Built
- `pipeline/daily.py`: ingest_day, build_day, train_day, score_day, decide_day, queue_day (+ hashes).
- `pipeline/orchestration.py`: six daily-partitioned assets, five asset checks (three blocking),
  `LabResource`, `output_hashes`, CLI backfill; `pipeline/definitions.py` for `dagster dev`.
- `build_lake` options for daily runs (shared bronze, `max_event_date`, check overrides); dbt var
  `max_event_date` so a day never reads later bronze.
- `InMemoryBroker(offset_base=...)`: a log start offset; daily ingests start at date ordinal x 1e7.

## Bug found and fixed
Per-day ingests restarted Kafka offsets at 0, so silver's per-partition watermark (ordered by offset)
saw earlier days "arrive" after later ones: on the default 14-day backfill, day 14's silver kept 9,954
events and quarantined 130,140 as too late, and every model fell back to the base rate. With offsets
continuing across days: 0 too late on every day; regression test
`test_a_day_builds_on_the_earlier_days_without_quarantining_them`.

## Local run: `python -m pipeline.orchestration` (default simulator, seed 42), 14 days in ~45 s
| day | model | known frauds | train rows | frauds that day | declined fraud | caught in review |
|---|---|---|---|---|---|---|
| 01 | base_rate | 0 | 10,031 | 132 | 0 | 0 |
| 04 | logistic | 10 | 39,814 | 110 | 20 | 13 |
| 07 | logistic | 83 | 69,869 | 147 | 19 | 24 |
| 10 | logistic | 206 | 100,096 | 165 | 20 | 25 |
| 14 | logistic | 427 | 140,094 | 86 | 19 | 24 |
Policy: top 0.2% declined, next 1% to review, 25 reviews/day. A placeholder for M4/M5, not a result.

## Notes
- Training labels are "chargeback arrived by the end of the day", everything else presumed legitimate
  (as in production); this is the label noise M5 studies.
- `model_copy` on a Dagster resource does not change the config Dagster rebuilds it from; tests build
  fresh resources.
