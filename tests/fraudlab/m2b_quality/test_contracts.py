"""Acceptance 1: the Pandera ingestion contract rejects deliberately corrupted rows, one per rule."""

from __future__ import annotations

import copy

import pytest

from streaming.schemas import CONTRACT_RULES, contract_violations, event_frame


def test_clean_simulator_events_pass_the_contract(events):
    assert contract_violations(event_frame(events)) == {}


def _corrupt(event, rule):
    e = copy.deepcopy(event)
    match rule:
        case "event_id_present":
            e["event_id"] = ""
        case "event_ts_plausible":
            e["event_ts"] = 4.2e9  # year 2103
        case "amount_positive":
            e["amount_cents"] = 0
        case "amount_plausible":
            e["amount_cents"] = 50_000_001
        case "card_id_for_card_events":
            e.pop("card_id")
        case "currency_supported":
            e["currency"] = "XXX"
        case "channel_known":
            e["channel"] = "telepathy"
        case "mcc_format":
            e["merchant_category"] = "grocery"
        case "country_iso2":
            e["geo"]["country"] = "USA"
        case "lat_range":
            e["geo"]["lat"] = 123.0
        case "lon_range":
            e["geo"]["lon"] = -190.0
        case "ip_format":
            e["ip"] = "not-an-ip"
        case _:
            raise AssertionError(f"no corruption for rule {rule}")
    return e


@pytest.mark.parametrize("rule", CONTRACT_RULES)
def test_each_rule_rejects_its_corrupted_fixture(events, rule):
    batch = [copy.deepcopy(e) for e in events[:20]]
    batch[7] = _corrupt(batch[7], rule)
    bad = contract_violations(event_frame(batch))
    assert list(bad) == [7], bad
    assert rule in bad[7]


def test_every_rule_has_a_fixture():
    assert len(CONTRACT_RULES) >= 10
    assert len(set(CONTRACT_RULES)) == len(CONTRACT_RULES)


def test_several_violations_on_one_row_are_all_reported(events):
    e = copy.deepcopy(events[0])
    e["amount_cents"], e["currency"] = 0, "XXX"
    bad = contract_violations(event_frame([e, events[1]]))
    assert list(bad) == [0] and {"amount_positive", "currency_supported"} <= set(bad[0])


def test_a_structurally_wrong_frame_raises_instead_of_passing(events):
    frame = event_frame(events[:5]).drop(columns=["currency"])
    with pytest.raises(ValueError, match="ingest contract"):
        contract_violations(frame)
