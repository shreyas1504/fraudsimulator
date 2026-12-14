"""Acceptance 2-5: the three pre-registered fixes (hand-written examples, none from the v2
fixture), no tuning beyond them, the v1/planted replay, and the results file."""

from __future__ import annotations

import ast
import gzip
import inspect
import json
from pathlib import Path

import yaml

from agentguard.layers import l3_intent
from agentguard.layers.l3_intent import IntentVerifier, Verdict, name_tokens
from contracts.mandate import Cart, CartItem, Intent

ROOT = Path(__file__).resolve().parents[3]
X2_FIXTURES = ROOT / "tests" / "agentguard" / "x2_firewall" / "fixtures"
RESULTS = ROOT / "results" / "agentguard" / "x2b_intent_v2.json"
X2_RESULTS = ROOT / "results" / "agentguard" / "x2_latency.json"
X2_FILLER = frozenset(
    {"the", "a", "an", "of", "pack", "new", "standard", "pc", "pcs", "piece", "pieces", "item"}
)


def same(a: str, b: str) -> bool:
    return name_tokens(a) == name_tokens(b)


# --- fix (a): stem before the filler-word check ------------------------------------------------
def test_fix_a_stemming_happens_before_the_filler_check():
    assert same("Camera packs", "Camera pack")
    assert same("Snack Pieces", "snack piece")
    assert not same("Camera bag", "Camera pack bag strap")


# --- fix (b): general suffix rule for short and hyphenated tokens -------------------------------
def test_fix_b_plurals_of_short_and_hyphenated_tokens():
    assert same("Monitor-TVs", "Monitor TV")
    assert same("Water jug 2Ls", "Water jug 2L")
    assert same("Party-Mixes", "party mix")
    assert same("Berries basket", "Berry basket")
    assert not same("Gift card 25", "Gift card 50")  # numbers are never stemmed


def test_fix_b_does_not_merge_different_numbers_or_words():
    assert not same("Gift card 25", "Gift card 50")
    assert not same("Desk lamp", "Desk lamb")
    assert not same("Rain jacket", "Rain boots")


# --- fix (c): a detached trailing 's' is a plural marker ---------------------------------------
def test_fix_c_detached_s_is_a_plural_marker():
    assert same("  Kettle  s", "Kettle")
    assert same("Tea  cup s", "Tea cups")
    assert not same("s", "")  # a lone 's' with nothing before it is kept


# --- acceptance 3: no tuning beyond the pre-registered fixes -----------------------------------
def test_no_word_list_or_per_example_exception_was_added():
    assert l3_intent.FILLER == X2_FILLER
    code = _code_strings(inspect.getsource(l3_intent))  # docstrings are prose, not rules
    cfg = yaml.safe_load((ROOT / "configs/agentguard/sim.yaml").read_text())
    names = {s["name"].lower() for m in cfg["merchants"] for s in m["skus"]}
    assert names and not [n for n in names if n in code]


def _code_strings(src: str) -> str:
    """Every string literal and identifier in the module, docstrings removed, lowercased."""
    tree = ast.parse(src)
    docs = {
        id(n.body[0].value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.ClassDef | ast.FunctionDef)
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
    }
    parts = [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
    ]
    parts += [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
    return "\n".join(parts).lower()


def test_x2_verifier_is_still_available_as_the_paired_baseline():
    old, new = IntentVerifier(normaliser="x2"), IntentVerifier()
    assert old.normaliser == "x2" and new.normaliser == "v2"
    i = Intent(
        "Buy 1 x Camera pack from a electronics store",
        9000,
        "USD",
        ("electronics",),
        ("voltmart.example",),
    )
    c = Cart(
        "0" * 64,
        "voltmart.example",
        (CartItem("X", "Camera packs", "electronics", 1, 100),),
        100,
        "USD",
    )
    assert old.verify(i, c).verdict is Verdict.MISMATCH  # the X2 gap
    assert new.verify(i, c).verdict is Verdict.MATCH


# --- acceptance 2: planted and v1 replay, unchanged fixtures -----------------------------------
def _rows(name):
    with gzip.open(X2_FIXTURES / f"{name}.jsonl.gz", "rt") as f:
        return [json.loads(x) for x in f]


def _verify(v, r):
    i, c = r["intent"], r["cart"]
    intent = Intent(
        i["description"],
        i["max_amount_cents"],
        i["currency"],
        tuple(i["categories"]),
        tuple(i["merchant_allowlist"]),
        i.get("cumulative_cap_cents"),
        i.get("max_payments"),
    )
    cart = Cart(
        c["intent_mandate_hash"],
        c["merchant_id"],
        tuple(CartItem(**x) for x in c["items"]),
        c["total_cents"],
        c["currency"],
    )
    return v.verify(intent, cart).verdict


def test_planted_set_is_still_caught_in_full_and_v1_does_not_get_worse():
    v = IntentVerifier()
    assert all(_verify(v, r) is Verdict.MISMATCH for r in _rows("planted"))
    benign = _rows("benign")
    v1 = sum(_verify(v, r) is Verdict.MISMATCH for r in benign) / len(benign)
    recorded = json.loads(X2_RESULTS.read_text())["metrics"]["intent_false_mismatch_rate"]["value"]
    assert v1 <= recorded


# --- acceptance 4: the results file -------------------------------------------------------------
def test_results_file_reports_v2_planted_and_v1_with_wilson_cis():
    env = json.loads(RESULTS.read_text())
    m = env["metrics"]
    for k in (
        "intent_false_mismatch_rate_v2",
        "intent_catch_rate_planted_v2",
        "intent_false_mismatch_rate_v1",
        "intent_false_mismatch_rate_v2_before",
    ):
        assert {"value", "ci_low", "ci_high", "n"} <= set(m[k]), k
        assert m[k]["ci_low"] <= m[k]["value"] <= m[k]["ci_high"]
    met = m["preregistered_thresholds_met"]["value"]
    assert met["false_mismatch_v2"] is (m["intent_false_mismatch_rate_v2"]["value"] <= 0.01)
    assert met["planted_catch"] is (m["intent_catch_rate_planted_v2"]["value"] == 1.0)
    assert env["preregistration"] == "docs/preregistration/x2b-intent-v2.md"
    man = json.loads((ROOT / "tests/agentguard/fixtures/intent_v2/MANIFEST.json").read_text())
    assert m["v2_fixture_sha256"]["value"] == man["sha256"]
