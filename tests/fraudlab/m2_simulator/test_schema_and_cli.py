"""Acceptance 5: events validate against the payment_attempt schema; the CLI writes them."""

from __future__ import annotations

import json

import pytest

from contracts.events import PaymentAttempt
from contracts.validate import validate
from fraudlab.data.simulator import load_config, simulate
from fraudlab.data.simulator.__main__ import main


def test_every_event_validates_against_the_contract(sim):
    for e in sim.events:
        validate(e, "payment_attempt")
        assert e["source"] == "card" and "card_id" in e
    PaymentAttempt.from_dict(sim.events[0])


def test_cli_writes_jsonl_and_summary(tmp_path):
    out = tmp_path / "events.jsonl"
    rc = main(
        [
            "--seed",
            "5",
            "--out",
            str(out),
            "--set",
            "days=2",
            "--set",
            "entities.n_customers=150",
        ]
    )
    assert rc == 0
    lines = out.read_text().splitlines()
    assert lines and json.loads(lines[0])["event_type"] == "payment_attempt"
    summary = json.loads((tmp_path / "events.summary.json").read_text())
    assert summary["events"] == len(lines) and summary["seed"] == 5


def test_bad_overrides_are_rejected():
    with pytest.raises(ValueError):
        load_config(overrides={"days": 0})
    with pytest.raises(KeyError):
        load_config(overrides={"nonexistent_key": 1})
    with pytest.raises(ValueError):
        simulate(load_config(overrides={"days": 1}), seed=-1)
