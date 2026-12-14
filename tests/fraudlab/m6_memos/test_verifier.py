"""The rule verifier: every planted false claim is caught, grounded memos pass."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fraudlab.explain.packet import FactsPacket
from fraudlab.explain.verifier import (
    ExactStringVerifier,
    GroundedVerifier,
    Verdict,
    number_matches,
)
from fraudlab.explain.writer import TemplateWriter

ROOT = Path(__file__).resolve().parents[3]
SETS = ROOT / "results" / "lab" / "m6_memos"


def _rules(result):
    return {r for r, _ in result.findings}


def test_number_matching_respects_the_written_precision():
    assert number_matches("0.25", 0.2501)
    assert number_matches("0.250", 0.2501)
    assert not number_matches("0.26", 0.2501)
    assert number_matches("1,249.50", 1249.5)
    assert number_matches("6", 6.2) is False
    assert number_matches("6.2", 6.2)


@pytest.mark.parametrize(
    ("old", "new", "rule"),
    [
        ("evt-000123", "evt-000124", "wrong_transaction_id"),
        ("1.834", "2.751", "wrong_number"),
        ("new device for card", "card transactions in the last hour", "wrong_number"),
        ("raised the fraud score by 0.912", "lowered the fraud score by 0.912", "wrong_direction"),
        ("new device for card", "new IP for card", "feature_not_in_packet"),
        ("new device for card", "favourite colour of card", "unknown_feature"),
        ("Recommendation: review", "Recommendation: approve", "wrong_action"),
    ],
)
def test_each_kind_of_false_claim_is_flagged(packet, old, new, rule):
    text = TemplateWriter().write(packet, style=0)
    assert old in text, text
    r = GroundedVerifier().verify(packet, text.replace(old, new, 1))
    assert r.verdict is Verdict.UNGROUNDED
    assert rule in _rules(r), r.findings


def test_unbacked_free_text_is_flagged(packet):
    text = (
        TemplateWriter().write(packet, style=0) + "\nThe merchant was reported for fraud last year."
    )
    r = GroundedVerifier().verify(packet, text)
    assert r.verdict is Verdict.UNGROUNDED
    assert "unsupported_claim" in _rules(r)


def test_optional_judge_is_consulted_only_after_the_rules_pass(packet):
    calls = []

    class Judge:
        def judge(self, pk, text):
            calls.append(text)
            return Verdict.UNGROUNDED, 0.9, "tone is accusatory"

    good = TemplateWriter().write(packet, style=0)
    r = GroundedVerifier(judge=Judge()).verify(packet, good)
    assert r.verdict is Verdict.UNGROUNDED and ("llm_judge", "tone is accusatory") in r.findings
    assert r.score == 0.9
    GroundedVerifier(judge=Judge()).verify(packet, good.replace("evt-000123", "evt-9"))
    assert len(calls) == 1  # rules already failed the second memo


def test_exact_string_baseline_rejects_paraphrases(packet):
    w, v = TemplateWriter(), ExactStringVerifier()
    assert v.verify(packet, w.write(packet, style=0)).verdict is Verdict.GROUNDED
    assert v.verify(packet, w.write(packet, style=1)).verdict is Verdict.UNGROUNDED


def _load(name):
    rows = [json.loads(x) for x in (SETS / name).read_text().splitlines() if x.strip()]
    return [(FactsPacket.from_dict(r["packet"]), r) for r in rows]


def test_frozen_planted_set_is_caught_in_full():
    """Acceptance 1: the verifier catches 100% of the planted false claims (300 of 300)."""
    rows = _load("planted.jsonl")
    assert len(rows) == 300
    v = GroundedVerifier()
    missed = [
        r["category"] for pk, r in rows if v.verify(pk, r["text"]).verdict is Verdict.GROUNDED
    ]
    assert missed == []


def test_frozen_grounded_set_false_flag_rate_is_at_most_two_percent():
    rows = _load("grounded.jsonl")
    assert len(rows) == 1000
    v = GroundedVerifier()
    flagged = sum(v.verify(pk, r["text"]).verdict is Verdict.UNGROUNDED for pk, r in rows)
    assert flagged / len(rows) <= 0.02
