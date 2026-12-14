"""Asset checks over the lake: null rates, amount ranges, freshness, row-count anomalies, label delay.

Each check returns a ``CheckResult`` and never raises on bad data: a failing check is reported (and,
with severity ``error``, would stop a downstream publish in the orchestrator), but the run completes.
The Dagster asset checks in m2b-dagster wrap these functions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import duckdb

from fraudlab.features.definitions import ALLOWED_LATENESS_SECONDS
from streaming.schemas import MAX_AMOUNT_CENTS

REQUIRED_SILVER_COLUMNS = (
    "event_id",
    "event_ts",
    "event_date",
    "entity_id",
    "device_id",
    "merchant_id",
    "amount_cents",
    "currency",
    "channel",
    "country",
)


@dataclass(frozen=True)
class CheckResult:
    name: str
    asset: str
    passed: bool
    severity: str  # "error": data must not be published; "warn": look at it
    observed: float
    threshold: float
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _one(con: duckdb.DuckDBPyConnection, sql: str) -> Any:
    return con.execute(sql).fetchone()[0]


# columns required only for one source: column -> the rows it is required on
CONDITIONAL_SILVER_COLUMNS = {"card_id": "source = 'card'", "session_id": "source = 'agent'"}


def check_null_rate(
    con: duckdb.DuckDBPyConnection,
    table: str,
    columns: list[str] | tuple[str, ...],
    max_rate: float = 0.0,
    conditional: dict[str, str] | None = None,
) -> CheckResult:
    """Worst null rate over ``columns`` (all rows) and ``conditional`` columns (only the rows
    matching their condition)."""
    scopes = dict.fromkeys(columns, "TRUE") | dict(conditional or {})
    rates = {}
    for c, where in scopes.items():
        n = _one(con, f"SELECT count(*) FROM {table} WHERE {where}")
        nulls = _one(con, f"SELECT count(*) FROM {table} WHERE ({where}) AND {c} IS NULL")
        rates[c] = nulls / n if n else 0.0
    n = _one(con, f"SELECT count(*) FROM {table}")
    worst = max(rates, key=lambda c: rates[c])
    return CheckResult(
        "null_rate",
        table,
        rates[worst] <= max_rate,
        "error",
        rates[worst],
        max_rate,
        f"worst column {worst}; rows {n}; rates {rates}",
    )


def check_amount_range(
    con: duckdb.DuckDBPyConnection, table: str, lo: int = 1, hi: int = MAX_AMOUNT_CENTS
) -> CheckResult:
    """Amounts within [lo, hi]; an agent browse step (no money moves) may be 0."""
    bad = _one(
        con,
        f"""SELECT count(*) FROM {table}
            WHERE amount_cents > {hi}
               OR (amount_cents < {lo}
                   AND NOT (source = 'agent' AND CAST(agent_action AS VARCHAR) = 'browse'))
               OR amount_cents < 0""",
    )
    return CheckResult(
        "amount_range",
        table,
        bad == 0,
        "error",
        bad,
        0,
        f"amount_cents outside [{lo}, {hi}] (agent browse steps may be 0)",
    )


def check_freshness(
    con: duckdb.DuckDBPyConnection,
    table: str,
    as_of: float,
    max_lag_seconds: float = ALLOWED_LATENESS_SECONDS,
) -> CheckResult:
    newest = _one(con, f"SELECT max(event_ts) FROM {table}")
    lag = float("inf") if newest is None else float(as_of) - float(newest)
    return CheckResult(
        "freshness",
        table,
        lag <= max_lag_seconds,
        "warn",
        lag,
        max_lag_seconds,
        f"newest event_ts {newest}, as of {as_of}",
    )


def check_row_count_anomaly(
    con: duckdb.DuckDBPyConnection, table: str, max_robust_z: float = 5.0, min_days: int = 3
) -> CheckResult:
    """Flag days whose row count is more than ``max_robust_z`` robust z-scores from the median.

    Robust z = |n - median| / (1.4826 * MAD), with the scale floored at 1% of the median (and 1 row)
    so a perfectly flat history does not make every tiny wobble an anomaly.
    """
    daily = con.execute(
        f"SELECT CAST(event_date AS VARCHAR), count(*) FROM {table} GROUP BY 1 ORDER BY 1"
    ).fetchall()
    if len(daily) < min_days:
        return CheckResult(
            "row_count_anomaly",
            table,
            True,
            "warn",
            0.0,
            max_robust_z,
            f"only {len(daily)} day(s); need {min_days} to judge",
        )
    counts = sorted(n for _, n in daily)
    mid = len(counts) // 2
    median = counts[mid] if len(counts) % 2 else (counts[mid - 1] + counts[mid]) / 2
    devs = sorted(abs(n - median) for n in counts)
    mad = devs[mid] if len(devs) % 2 else (devs[mid - 1] + devs[mid]) / 2
    scale = max(1.4826 * mad, 0.01 * median, 1.0)
    z = {d: abs(n - median) / scale for d, n in daily}
    flagged = sorted(d for d, v in z.items() if v > max_robust_z)
    return CheckResult(
        "row_count_anomaly",
        table,
        not flagged,
        "warn",
        max(z.values()),
        max_robust_z,
        f"anomalous days: {flagged}" if flagged else f"{len(daily)} days, median {median}",
    )


def check_label_delay(
    con: duckdb.DuckDBPyConnection, table: str, min_seconds: float, max_seconds: float
) -> CheckResult:
    """No fraud label may become available sooner than the minimum chargeback delay (or later than
    the window), and availability must equal event time plus delay."""
    bad = _one(
        con,
        f"""SELECT count(*) FROM {table}
            WHERE is_fraud AND (label_delay_seconds < {min_seconds}
                                OR label_delay_seconds > {max_seconds}
                                OR label_available_ts <> event_ts + label_delay_seconds)""",
    )
    return CheckResult(
        "label_delay",
        table,
        bad == 0,
        "error",
        bad,
        0,
        f"fraud labels with delay outside [{min_seconds}, {max_seconds}] s or inconsistent",
    )


def run_checks(
    con: duckdb.DuckDBPyConnection,
    as_of: float | None = None,
    max_amount_cents: int = MAX_AMOUNT_CENTS,
    as_of_offset_seconds: float = 0.0,
) -> list[CheckResult]:
    """All checks on a built lake. Freshness is judged against the newest bronze event by default
    (silver must keep up with what was ingested), so the result does not depend on the wall clock.
    ``as_of_offset_seconds`` shifts that reference (to test or to tighten the check)."""
    from pipeline.lakehouse import CHARGEBACK

    if as_of is None:
        as_of = _one(con, "SELECT max(event_ts) FROM stg_bronze_events")
    as_of = float(as_of) + as_of_offset_seconds
    return [
        check_null_rate(
            con, "silver_events", REQUIRED_SILVER_COLUMNS, conditional=CONDITIONAL_SILVER_COLUMNS
        ),
        check_amount_range(con, "silver_events", hi=max_amount_cents),
        check_freshness(con, "silver_events", as_of),
        check_row_count_anomaly(con, "silver_events"),
        check_label_delay(
            con,
            "gold_labels",
            CHARGEBACK["min_days"] * 86400,
            CHARGEBACK["max_days"] * 86400,
        ),
    ]
