"""Producer: fault injection (duplicates, late, malformed), keyed by card id."""

from __future__ import annotations

import json

from streaming.producer import FaultConfig, plan_messages, publish
from streaming.schemas import MalformedEvent, parse_event

FAULTS = FaultConfig(duplicate_rate=0.01, late_rate=0.03, malformed_rate=0.005)


def test_fault_rates_are_close_to_config_and_deterministic(events):
    msgs, rep = plan_messages(events, seed=3, faults=FAULTS)
    again, rep2 = plan_messages(events, seed=3, faults=FAULTS)
    assert msgs == again and rep == rep2
    n = len(events)
    assert rep.events == n
    assert rep.messages == n + rep.duplicates + rep.malformed == len(msgs)
    assert 0.5 * FAULTS.duplicate_rate * n <= rep.duplicates <= 1.5 * FAULTS.duplicate_rate * n
    assert 0.5 * FAULTS.malformed_rate * n <= rep.malformed <= 1.6 * FAULTS.malformed_rate * n + 2
    assert rep.out_of_order > 0
    assert rep.max_lateness_seconds <= 6 * 3600


def test_duplicates_are_byte_identical_and_malformed_fail_parsing(events):
    msgs, rep = plan_messages(events, seed=3, faults=FAULTS)
    values = [v for _, v, _ in msgs]
    dup_values = [v for _, v, kind in msgs if kind == "duplicate"]
    assert len(dup_values) == rep.duplicates and all(values.count(v) >= 2 for v in dup_values[:20])
    bad = [v for _, v, kind in msgs if kind == "malformed"]
    reasons = set()
    for v in bad:
        try:
            parse_event(v)
        except MalformedEvent as e:
            reasons.add(e.reason.split(":")[0])
        else:
            raise AssertionError("malformed message parsed")
    assert {"invalid_json", "schema"} <= reasons


def test_messages_are_keyed_by_card_and_keep_per_card_order(events, broker):
    rep = publish(broker.producer(), "transactions", events, seed=3, faults=FAULTS)
    assert rep.messages == sum(broker.end_offsets("transactions").values())
    sent_order = {}
    for i, (_, value, kind) in enumerate(plan_messages(events, seed=3, faults=FAULTS)[0]):
        if kind == "event":
            sent_order[json.loads(value)["event_id"]] = i
    seen_card_partition = {}
    for rec in broker.messages("transactions"):
        if rec.key is None:
            continue
        seen_card_partition.setdefault(rec.key, set()).add(rec.partition)
    assert all(len(p) == 1 for p in seen_card_partition.values())
    for p in range(3):
        last, seen = {}, set()
        for rec in broker.messages("transactions", partition=p):
            try:
                eid = parse_event(rec.value)["event_id"]
            except MalformedEvent:
                continue
            if eid in seen:  # a duplicate is re-sent later, after newer events of its card
                continue
            seen.add(eid)
            if eid in sent_order:
                assert sent_order[eid] >= last.get(rec.key, -1)
                last[rec.key] = sent_order[eid]
