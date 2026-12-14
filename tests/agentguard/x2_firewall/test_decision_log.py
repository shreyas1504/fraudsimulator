"""Acceptance 5: the hash-chained decision log detects any edit, deletion or reorder."""

from __future__ import annotations

import copy
import json

from hypothesis import given, settings
from hypothesis import strategies as st

from agentguard.decision_log import DecisionLog, verify_chain


def chain(n: int = 50) -> DecisionLog:
    log = DecisionLog()
    for k in range(n):
        log.append({"k": k, "action": ["approve", "step_up", "decline"][k % 3], "amount": k * 7})
    return log


def test_untouched_chain_verifies_and_head_is_stable():
    log = chain()
    assert verify_chain(log.entries).ok
    assert verify_chain(log.entries, expected_head=log.head).ok
    assert chain().head == log.head  # deterministic: no wall clock inside the hash


@settings(max_examples=300, deadline=None)
@given(
    kind=st.sampled_from(["edit", "delete", "swap", "truncate_middle"]),
    i=st.integers(0, 49),
    j=st.integers(0, 49),
    field=st.sampled_from(["k", "action", "amount"]),
)
def test_any_tampering_is_detected(kind, i, j, field):
    log = chain()
    entries = copy.deepcopy(log.entries)
    if kind == "edit":
        body = entries[i]["record"]
        body[field] = body[field] + 1 if isinstance(body[field], int) else body[field] + "x"
    elif kind == "delete":
        del entries[i]
    elif kind == "swap":
        if i == j:
            j = (i + 1) % 50
        entries[i], entries[j] = entries[j], entries[i]
    else:
        lo, hi = sorted((i, j))
        if hi - lo < 1:
            lo, hi = (lo, lo + 1) if lo < 49 else (lo - 1, lo)
        lo = max(lo, 1)
        hi = max(hi, lo + 1)
        del entries[lo:hi]
    assert not verify_chain(entries, expected_head=log.head).ok


def test_tail_truncation_needs_the_anchored_head():
    log = chain()
    cut = log.entries[:-3]
    assert verify_chain(cut).ok  # a plain chain cannot see a clean tail cut...
    assert not verify_chain(cut, expected_head=log.head).ok  # ...the anchored head can


def test_file_backed_log_round_trips_and_detects_on_disk_edits(tmp_path):
    p = tmp_path / "decisions.jsonl"
    log = DecisionLog(path=p)
    for k in range(5):
        log.append({"k": k})
    reloaded = DecisionLog.load(p)
    assert reloaded.head == log.head and verify_chain(reloaded.entries).ok
    lines = p.read_text().splitlines()
    row = json.loads(lines[2])
    row["record"]["k"] = 99
    lines[2] = json.dumps(row)
    p.write_text("\n".join(lines) + "\n")
    res = verify_chain(DecisionLog.load(p).entries)
    assert not res.ok and res.index == 2


def test_plain_unhashed_log_baseline_detects_nothing():
    """Pre-registered baseline: a plain append-only list carries no evidence at all."""
    plain = [{"k": k} for k in range(10)]
    tampered = plain[:3] + plain[4:]
    assert len(tampered) == 9  # nothing in the data itself says an entry is missing


def test_firewall_logs_every_decision(firewall, benign_sessions, context_for):
    for s in benign_sessions[:20]:
        sub = s.submissions[0]
        firewall.check(s.intent, sub.cart, context_for(s, sub))
    assert len(firewall.log.entries) == 20
    assert verify_chain(firewall.log.entries, expected_head=firewall.log.head).ok
    rec = firewall.log.entries[0]["record"]
    assert rec["cart_mandate_id"] and rec["decision"]["action"] in ("approve", "step_up", "decline")
