"""Offline features: one DuckDB query over the event log (in arrival order), point in time.

Each event is joined to the same card's earlier-arrived events inside its 30-day window (an
inequality join DuckDB plans as a range join); the 1-hour and 24-hour features are FILTERed
aggregates over the same join. Events beyond the allowed lateness are removed first, using a
running watermark window over arrival order.
"""

from __future__ import annotations

from typing import Any

import duckdb
import pandas as pd

from fraudlab.features.definitions import (
    ALLOWED_LATENESS_SECONDS,
    DAY,
    HOUR,
    WINDOW_30D,
    Features,
    check_unique,
)

OFFLINE_SQL = f"""
WITH marked AS (
    SELECT *,
           max(event_ts) OVER (ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
               AS watermark
    FROM events
),
acc AS (
    SELECT * FROM marked
    WHERE watermark IS NULL OR event_ts >= watermark - {ALLOWED_LATENESS_SECONDS}
)
SELECT e.event_id,
       1 + count(f.seq) FILTER (WHERE f.event_ts > e.event_ts - {HOUR}) AS card_tx_count_1h,
       1 + count(f.seq) FILTER (WHERE f.event_ts > e.event_ts - {DAY}) AS card_tx_count_24h,
       1 + count(DISTINCT f.device_id) FILTER (
               WHERE f.event_ts > e.event_ts - {DAY} AND f.device_id <> e.device_id
           ) AS card_distinct_devices_24h,
       e.amount / median(f.amount) AS amount_vs_card_median_30d
FROM acc e
LEFT JOIN acc f
  ON f.card_id = e.card_id
 AND f.seq < e.seq
 AND f.event_ts < e.event_ts
 AND f.event_ts > e.event_ts - {WINDOW_30D}
GROUP BY e.event_id, e.event_ts, e.device_id, e.amount
"""


def _frame(events: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "seq": range(len(events)),
            "event_id": [e["event_id"] for e in events],
            "event_ts": [float(e["event_ts"]) for e in events],
            "card_id": [e["card_id"] for e in events],
            "device_id": [e["device_id"] for e in events],
            "amount": [float(e["amount_cents"]) for e in events],
        }
    )


def offline_features(
    events: list[dict[str, Any]], con: duckdb.DuckDBPyConnection | None = None
) -> dict[str, Features | None]:
    """Features for every event (``None`` for events dropped as too late)."""
    check_unique(events)
    own = con is None
    con = con or duckdb.connect()
    try:
        con.register("events", _frame(events))
        rows = con.execute(OFFLINE_SQL).fetchall()
        con.unregister("events")
    finally:
        if own:
            con.close()
    out: dict[str, Features | None] = dict.fromkeys((e["event_id"] for e in events), None)
    for event_id, c1, c24, dev, ratio in rows:
        out[event_id] = {
            "card_tx_count_1h": int(c1),
            "card_tx_count_24h": int(c24),
            "card_distinct_devices_24h": int(dev),
            "amount_vs_card_median_30d": None if ratio is None else float(ratio),
        }
    return out
