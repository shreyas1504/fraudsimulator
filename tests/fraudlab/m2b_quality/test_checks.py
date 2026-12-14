"""Asset checks: null rates, amount ranges, freshness, row-count anomalies, label delay."""

from __future__ import annotations

import duckdb
import pytest
from pipeline.checks import (
    check_amount_range,
    check_freshness,
    check_label_delay,
    check_null_rate,
    check_row_count_anomaly,
    run_checks,
)

from pipeline.lakehouse import connect


@pytest.fixture
def con(lake):
    c = connect(lake["root"])
    yield c
    c.close()


def test_all_checks_pass_on_a_clean_lake(lake):
    checks = lake["report"].checks
    names = {c["name"] for c in checks}
    assert {"null_rate", "amount_range", "freshness", "row_count_anomaly", "label_delay"} <= names
    assert all(c["passed"] for c in checks), [c for c in checks if not c["passed"]]


def test_run_checks_never_raises_and_reports_each_check(con):
    results = run_checks(con)
    assert all(r.severity in ("warn", "error") for r in results)
    assert len(results) >= 5


def _scratch(con):
    s = duckdb.connect()
    s.register("src", con.execute("select * from silver_events").df())
    s.execute("create table silver_events as select * from src")
    return s


def test_null_rate_fails_when_a_required_column_has_nulls(con):
    s = _scratch(con)
    s.execute(
        "update silver_events set device_id = null where event_id in "
        "(select event_id from silver_events limit 50)"
    )
    r = check_null_rate(s, "silver_events", ["device_id", "card_id"], max_rate=0.001)
    assert not r.passed and r.observed > 0.001


def test_amount_range_fails_on_out_of_range_amounts(con):
    s = _scratch(con)
    s.execute(
        "update silver_events set amount_cents = -5 where event_id in "
        "(select event_id from silver_events limit 3)"
    )
    r = check_amount_range(s, "silver_events", lo=1, hi=5_000_000)
    assert not r.passed and r.observed == 3


def test_freshness_fails_when_silver_lags_bronze(con):
    newest = con.execute("select max(event_ts) from silver_events").fetchone()[0]
    assert check_freshness(con, "silver_events", as_of=newest + 600, max_lag_seconds=3600).passed
    r = check_freshness(con, "silver_events", as_of=newest + 2 * 86400, max_lag_seconds=3600)
    assert not r.passed and r.observed > 3600


def test_row_count_anomaly_flags_a_day_that_lost_most_rows(con):
    s = duckdb.connect()
    s.execute(
        "create table daily as select d::date as event_date, n from (values "
        "('2026-01-01', 1000), ('2026-01-02', 1040), ('2026-01-03', 980), ('2026-01-04', 1010), "
        "('2026-01-05', 120), ('2026-01-06', 995)) t(d, n)"
    )
    s.execute("create table t as select event_date from daily, range(n) r(i) where i < n")
    r = check_row_count_anomaly(s, "t", max_robust_z=5.0)
    assert not r.passed and "2026-01-05" in r.detail
    assert check_row_count_anomaly(con, "silver_events", max_robust_z=5.0).passed


def test_label_delay_fails_when_a_label_arrives_too_early(con):
    s = duckdb.connect()
    s.register("src", con.execute("select * from gold_labels").df())
    s.execute("create table gold_labels as select * from src")
    s.execute(
        "update gold_labels set label_delay_seconds = 60, label_available_ts = event_ts + 60 "
        "where event_id in (select event_id from gold_labels where is_fraud limit 1)"
    )
    r = check_label_delay(s, "gold_labels", min_seconds=2 * 86400, max_seconds=120 * 86400)
    assert not r.passed and r.observed == 1
