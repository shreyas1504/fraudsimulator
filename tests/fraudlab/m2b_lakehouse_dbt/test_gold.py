"""Acceptance 3: no label is visible before its chargeback delay; gold features match the
feature definitions."""

from __future__ import annotations

from pipeline.lakehouse import CHARGEBACK

from fraudlab.features.offline_duckdb import offline_features


def test_no_label_is_visible_before_its_delay(lake, con):
    as_of = lake["as_of"]
    leaked = con.execute(
        "select count(*) from gold_labels_as_of where label_known and label_available_ts > ?",
        [as_of],
    ).fetchone()[0]
    assert leaked == 0
    pending, known = con.execute(
        """
        select count(*) filter (where not label_known), count(*) filter (where label_known)
        from gold_labels_as_of where is_fraud_truth
        """
    ).fetchone()
    assert pending > 0 and known > 0
    assert con.execute("select max(event_ts) from gold_labels_as_of").fetchone()[0] <= as_of


def test_chargeback_delays_are_within_the_configured_range(con):
    lo, hi = CHARGEBACK["min_days"] * 86400, CHARGEBACK["max_days"] * 86400
    fmin, fmax, fdistinct = con.execute(
        "select min(label_delay_seconds), max(label_delay_seconds), count(distinct label_delay_seconds)"
        " from gold_labels where is_fraud"
    ).fetchone()
    assert lo <= fmin and fmax <= hi and fdistinct > 10
    benign = con.execute(
        "select distinct label_delay_seconds from gold_labels where not is_fraud"
    ).fetchall()
    assert benign == [(hi,)]  # 'not fraud' is only known once the chargeback window closes


def test_gold_features_match_the_feature_definitions(con, events):
    rows = con.execute(
        "select event_id, card_tx_count_1h, card_tx_count_24h, card_distinct_devices_24h,"
        " amount_vs_card_median_30d from gold_features"
    ).fetchall()
    gold = {
        r[0]: {
            "card_tx_count_1h": r[1],
            "card_tx_count_24h": r[2],
            "card_distinct_devices_24h": r[3],
            "amount_vs_card_median_30d": r[4],
        }
        for r in rows
    }
    in_time_order = sorted(events, key=lambda e: (e["event_ts"], e["event_id"]))
    assert gold == offline_features(in_time_order)


def test_model_inputs_join_features_and_labels(con, lake):
    n, cols = (
        con.execute("select count(*) from gold_model_inputs").fetchone()[0],
        [
            r[0]
            for r in con.execute("select column_name from (describe gold_model_inputs)").fetchall()
        ],
    )
    assert n == lake["report"].silver_rows
    for c in ("card_tx_count_1h", "amount_vs_card_median_30d", "is_fraud", "label_available_ts"):
        assert c in cols
    assert (lake["root"] / "gold" / "model_inputs.parquet").exists()
