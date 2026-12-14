"""Acceptance: agent sessions flow through stream -> bronze -> silver -> gold like card events."""

from __future__ import annotations

from collections import Counter

from fraudlab.features.offline_duckdb import offline_features


def test_every_attack_type_is_produced(agent_events, attack_types):
    produced = {e["ground_truth"].get("attack_type") for e in agent_events}
    assert set(attack_types) <= produced
    assert all(e["source"] == "agent" for e in agent_events)


def test_every_attack_type_reaches_gold_with_ground_truth_intact(con, agent_events, attack_types):
    gold = {
        r[0]: r[1:]
        for r in con.execute(
            "select event_id, is_fraud, scenario, attack_type, variant from gold_labels "
            "where source = 'agent'"
        ).fetchall()
    }
    assert set(gold) == {e["event_id"] for e in agent_events}
    for e in agent_events:
        gt = e["ground_truth"]
        assert gold[e["event_id"]] == (
            gt["is_fraud"],
            gt["scenario"],
            gt.get("attack_type"),
            gt.get("variant"),
        ), e["event_id"]
    in_gold = {r[0] for r in con.execute("select distinct attack_type from gold_model_inputs")}
    assert set(attack_types) <= in_gold


def test_card_and_agent_events_share_tables_distinguished_by_source(con, card_events, agent_events):
    for table in ("silver_events", "gold_features", "gold_labels", "gold_model_inputs"):
        col = "source" if table != "gold_features" else "s.source"
        join = "" if table != "gold_features" else " f join silver_events s using (event_id)"
        got = dict(con.execute(f"select {col}, count(*) from {table}{join} group by 1").fetchall())
        assert got == {"card": len(card_events), "agent": len(agent_events)}, table


def test_nothing_is_quarantined_and_every_check_passes(lake):
    rep = lake["report"]
    assert rep.dbt_failed == []
    assert rep.contract_quarantined == 0 and rep.too_late_quarantined == 0
    assert all(c["passed"] for c in rep.checks), [c for c in rep.checks if not c["passed"]]


def test_card_features_are_unchanged_by_agent_traffic(con, card_events):
    rows = con.execute(
        "select f.event_id, card_tx_count_1h, card_tx_count_24h, card_distinct_devices_24h, "
        "amount_vs_card_median_30d from gold_features f join silver_events s using (event_id) "
        "where s.source = 'card'"
    ).fetchall()
    gold = {
        r[0]: dict(
            zip(
                (
                    "card_tx_count_1h",
                    "card_tx_count_24h",
                    "card_distinct_devices_24h",
                    "amount_vs_card_median_30d",
                ),
                r[1:],
                strict=True,
            )
        )
        for r in rows
    }
    ordered = sorted(card_events, key=lambda e: (e["event_ts"], e["event_id"]))
    assert gold == offline_features(ordered)


def test_agent_features_count_the_users_own_activity(con):
    # Agent events have no card: their velocity features are per user (entity 'user:<id>').
    bad = con.execute(
        """
        select count(*) from gold_features f join silver_events s using (event_id)
        where s.source = 'agent' and (s.entity_id <> 'user:' || s.customer_id
                                      or f.card_tx_count_24h < 1)
        """
    ).fetchone()[0]
    assert bad == 0
    busiest = con.execute(
        "select max(card_tx_count_24h) from gold_features f join silver_events s using (event_id) "
        "where s.source = 'agent'"
    ).fetchone()[0]
    assert busiest > 1


def test_a_session_stays_in_one_partition_in_step_order(con):
    rows = con.execute(
        "select session_id, kafka_partition, kafka_offset, step_index from silver_events "
        "where source = 'agent' order by session_id, kafka_offset"
    ).fetchall()
    parts: dict[str, set[int]] = {}
    last: dict[str, int] = {}
    for sid, part, _, step in rows:
        parts.setdefault(sid, set()).add(part)
        assert step > last.get(sid, -1), sid
        last[sid] = step
    assert all(len(p) == 1 for p in parts.values())


def test_browse_steps_with_zero_amount_are_valid(con, agent_events):
    browse = Counter(e["agent_context"]["action"] for e in agent_events)["browse"]
    assert browse > 0
    n = con.execute(
        "select count(*) from silver_events where agent_action = 'browse' and amount_cents = 0"
    ).fetchone()[0]
    assert n == browse
