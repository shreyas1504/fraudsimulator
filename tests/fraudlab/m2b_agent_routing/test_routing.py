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
    in_gold = {
        r[0] for r in con.execute("select distinct attack_type from gold_model_inputs").fetchall()
    }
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


def test_a_session_stays_in_one_partition_and_out_of_order_steps_are_late(con):
    # The producer delivers ~2% of events late on purpose, so a session's steps can arrive out of
    # order. All of a session's steps share a partition (keyed by session), so a step that arrives
    # after a later step is behind that partition's watermark and must be classed late.
    rows = con.execute(
        "select session_id, kafka_partition, step_index, event_ts, arrival_class "
        "from silver_events where source = 'agent' order by session_id, kafka_offset"
    ).fetchall()
    parts: dict[str, set[int]] = {}
    newest: dict[str, float] = {}
    out_of_order = 0
    for sid, part, _, ts, arrival in rows:
        parts.setdefault(sid, set()).add(part)
        if ts < newest.get(sid, float("-inf")):
            out_of_order += 1
            assert arrival == "late", sid
        newest[sid] = max(newest.get(sid, float("-inf")), ts)
    assert all(len(p) == 1 for p in parts.values())
    by_time = con.execute(
        "select count(*) from (select step_index, lag(step_index) over "
        "(partition by session_id order by event_ts, step_index) as prev from silver_events "
        "where source = 'agent') where prev >= step_index"
    ).fetchone()[0]
    assert by_time == 0  # in event time, steps are in order


def test_browse_steps_with_zero_amount_are_valid(con, agent_events):
    browse = Counter(e["agent_context"]["action"] for e in agent_events)["browse"]
    assert browse > 0
    n = con.execute(
        "select count(*) from silver_events where agent_action = 'browse' and amount_cents = 0"
    ).fetchone()[0]
    assert n == browse


def test_sessions_are_spread_over_the_period_keeping_their_own_timing():
    from pipeline.agents import agent_events

    start, days = 1_767_225_600.0, 4
    raw = agent_events(seed=1, n_sessions=200)
    spread = agent_events(seed=1, n_sessions=200, start_ts=start, end_ts=start + days * 86400)
    assert all(start <= e["event_ts"] < start + days * 86400 for e in spread)
    per_day = Counter(int((e["event_ts"] - start) // 86400) for e in spread)
    assert set(per_day) == set(range(days)) and min(per_day.values()) > 0.1 * len(spread)

    def gaps(events):
        by_session: dict[str, list[float]] = {}
        for e in events:
            by_session.setdefault(e["agent_context"]["session_id"], []).append(e["event_ts"])
        return {
            s: [round(b - a, 3) for a, b in zip(sorted(ts), sorted(ts)[1:], strict=False)]
            for s, ts in by_session.items()
        }

    g_raw, g_spread = gaps(raw), gaps(spread)
    for sid, g in g_spread.items():
        assert g == g_raw[sid][: len(g)]  # same gaps (a session cut at the end keeps its prefix)
    assert agent_events(seed=1, n_sessions=200, start_ts=start, end_ts=start + 86400) == (
        agent_events(seed=1, n_sessions=200, start_ts=start, end_ts=start + 86400)
    )
