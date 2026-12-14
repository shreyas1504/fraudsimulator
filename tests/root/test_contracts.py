"""agent-ops gate (part 1): contracts are valid, strict, stable and usable."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st
from jsonschema import Draft202012Validator, ValidationError

from contracts import (
    CONTRACT_VERSION,
    canonical,
    detector,
    events,
    mandate,
    policy,
    results,
)
from contracts.validate import SCHEMA_DIR, load_schema, validate

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_NAMES = ["mandate", "payment_attempt", "detector", "decision_policy", "results_envelope"]


def intent_dict() -> dict:
    return {
        "schema_version": "1.0",
        "mandate_type": "intent",
        "mandate_id": "m-intent-1",
        "user_id": "u-1",
        "agent_id": "a-1",
        "issued_at": 1_700_000_000,
        "expires_at": 1_700_086_400,
        "nonce": "n" * 16,
        "intent": {
            "description": "running shoes under $120, Nike or Asics, this week",
            "max_amount_cents": 12000,
            "currency": "USD",
            "categories": ["footwear"],
            "merchant_allowlist": ["shoeshop.example", "runfast.example"],
            "cumulative_cap_cents": 12000,
            "max_payments": 1,
        },
        "signature": {"alg": "Ed25519", "key_id": "user-key-1", "value": "c2ln"},
    }


def cart_dict(intent_hash: str) -> dict:
    return {
        "schema_version": "1.0",
        "mandate_type": "cart",
        "mandate_id": "m-cart-1",
        "user_id": "u-1",
        "agent_id": "a-1",
        "issued_at": 1_700_000_100,
        "expires_at": 1_700_003_700,
        "nonce": "c" * 16,
        "cart": {
            "intent_mandate_hash": intent_hash,
            "merchant_id": "shoeshop.example",
            "items": [
                {
                    "sku": "NK-1",
                    "name": "Nike Pegasus",
                    "category": "footwear",
                    "quantity": 1,
                    "unit_price_cents": 11000,
                }
            ],
            "total_cents": 11000,
            "currency": "USD",
        },
        "signature": {"alg": "Ed25519", "key_id": "agent-key-1", "value": "c2ln"},
    }


def event_dict(agent: bool = True) -> dict:
    ev = {
        "schema_version": "1.0",
        "event_type": "payment_attempt",
        "event_id": "e-1",
        "event_ts": 1_700_000_200.5,
        "source": "agent" if agent else "card",
        "customer_id": "u-1",
        "merchant_id": "shoeshop.example",
        "merchant_category": "footwear",
        "amount_cents": 11000,
        "currency": "USD",
        "channel": "agent_api" if agent else "ecom",
        "device_id": "dev-1",
        "ip": "203.0.113.7",
        "geo": {"country": "US"},
    }
    if agent:
        ev["agent_context"] = {
            "agent_id": "a-1",
            "session_id": "s-1",
            "step_index": 3,
            "action": "pay",
            "intent_mandate_id": "m-intent-1",
            "cart_mandate_id": "m-cart-1",
            "cart_mandate_hash": "a" * 64,
        }
        ev["ground_truth"] = {
            "is_fraud": True,
            "scenario": "agent_attack",
            "attack_type": "prompt_injection",
            "taxonomy": {"owasp_llm": ["LLM01"], "mitre_atlas": ["AML.T0051"]},
        }
    return ev


# ------------------------------------------------------------------ schemas


@pytest.mark.parametrize("name", SCHEMA_NAMES)
def test_schema_is_valid_draft_2020_12(name):
    Draft202012Validator.check_schema(load_schema(name))


def test_lock_file_matches_schemas_and_version():
    lock = json.loads((ROOT / "contracts" / "schemas.lock.json").read_text())
    assert lock["contract_version"] == CONTRACT_VERSION
    for name in SCHEMA_NAMES:
        import hashlib

        digest = hashlib.sha256((SCHEMA_DIR / f"{name}.schema.json").read_bytes()).hexdigest()
        assert lock["schemas"][name] == digest, (
            f"{name} schema changed without bumping contracts/schemas.lock.json "
            "(contract changes require a request to the integrator and a version bump)"
        )


def test_valid_intent_and_cart_pass():
    validate(intent_dict(), "mandate")
    m = mandate.mandate_from_dict(intent_dict())
    validate(cart_dict(m.hash()), "mandate")


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d.pop("nonce"),
        lambda d: d.update(schema_version="9.9"),
        lambda d: d["signature"].update(alg="none"),
        lambda d: d["intent"].update(max_amount_cents=-1),
        lambda d: d["intent"].update(merchant_allowlist=[]),
        lambda d: d.update(mandate_type="cart"),  # cart without cart body
        lambda d: d.update(surprise="field"),
    ],
)
def test_invalid_mandates_are_rejected(mutate):
    d = intent_dict()
    mutate(d)
    with pytest.raises(ValidationError):  # jsonschema.ValidationError
        validate(d, "mandate")


def test_unknown_schema_version_is_rejected_cleanly():
    d = intent_dict()
    d["schema_version"] = "2.0"
    with pytest.raises(mandate.UnknownSchemaVersion):
        mandate.mandate_from_dict(d)


def test_unknown_signature_algorithm_is_rejected_cleanly():
    d = intent_dict()
    d["signature"]["alg"] = "RSA-PSS"
    with pytest.raises(mandate.UnsupportedAlgorithm):
        mandate.mandate_from_dict(d)


def test_payment_attempt_card_and_agent_validate():
    validate(event_dict(agent=True), "payment_attempt")
    validate(event_dict(agent=False), "payment_attempt")
    bad = event_dict()
    bad["ground_truth"]["attack_type"] = "not-an-attack"
    with pytest.raises(ValidationError):
        validate(bad, "payment_attempt")


def test_event_dataclass_roundtrip_matches_schema():
    d = event_dict()
    ev = events.PaymentAttempt.from_dict(d)
    assert ev.to_dict() == d
    validate(ev.to_dict(), "payment_attempt")
    stripped = ev.without_ground_truth().to_dict()
    assert "ground_truth" not in stripped
    validate(stripped, "payment_attempt")


def test_attack_taxonomy_is_complete():
    assert len(events.ATTACK_TYPES) == 7
    assert set(events.ATTACK_TAXONOMY) == set(events.ATTACK_TYPES)
    for tags in events.ATTACK_TAXONOMY.values():
        assert tags["owasp_llm"] and tags["mitre_atlas"]


# ------------------------------------------------------------------ canonical + mandate


def test_canonical_json_is_order_independent_and_compact():
    a = canonical.canonical_json({"b": 1, "a": [1, 2], "c": {"y": 1, "x": 2}})
    b = canonical.canonical_json({"c": {"x": 2, "y": 1}, "a": [1, 2], "b": 1})
    assert a == b == b'{"a":[1,2],"b":1,"c":{"x":2,"y":1}}'


@given(st.dictionaries(st.text(min_size=1, max_size=5), st.integers(), min_size=1, max_size=8))
def test_canonical_json_order_independent_property(d):
    shuffled = dict(reversed(list(d.items())))
    assert canonical.canonical_json(d) == canonical.canonical_json(shuffled)


def test_signing_bytes_exclude_signature_and_hash_detects_tampering():
    m = mandate.mandate_from_dict(intent_dict())
    other = intent_dict()
    other["signature"]["value"] = "ZGlmZmVyZW50"
    m2 = mandate.mandate_from_dict(other)
    assert m.signing_bytes() == m2.signing_bytes()
    assert m.hash() == m2.hash()
    tampered = intent_dict()
    tampered["intent"]["max_amount_cents"] = 99999
    assert mandate.mandate_from_dict(tampered).hash() != m.hash()


def test_cart_binds_to_intent_hash():
    intent = mandate.mandate_from_dict(intent_dict())
    cart = mandate.mandate_from_dict(cart_dict(intent.hash()))
    assert cart.cart.intent_mandate_hash == intent.hash()
    assert cart.to_dict() == cart_dict(intent.hash())


@given(
    st.integers(min_value=0, max_value=10**7),
    st.text(alphabet="abcdefghij", min_size=1, max_size=6),
)
def test_mandate_roundtrip_property(amount, merchant):
    d = intent_dict()
    d["intent"]["max_amount_cents"] = amount
    d["intent"]["merchant_allowlist"] = [merchant]
    m = mandate.mandate_from_dict(copy.deepcopy(d))
    assert m.to_dict() == d
    validate(m.to_dict(), "mandate")


# ------------------------------------------------------------------ detector + policy


class GoodDetector:
    name = "good"
    contract_version = CONTRACT_VERSION

    def fit(self, X, y, sample_weight=None):
        self.rate_ = float(np.mean(y))
        return self

    def predict_proba(self, X):
        n = len(X)
        p = np.full(n, self.rate_)
        return np.column_stack([1 - p, p])


class BadDetector(GoodDetector):
    def predict_proba(self, X):
        return np.full(len(X), 1.5)  # wrong shape and out of range


def test_detector_contract_helper():
    rng = np.random.default_rng(0)
    X, y = rng.normal(size=(50, 3)), (rng.random(50) < 0.2).astype(int)
    detector.check_detector_contract(GoodDetector(), X, y)
    with pytest.raises(AssertionError):
        detector.check_detector_contract(BadDetector(), X, y)
    assert isinstance(GoodDetector(), detector.Detector)


def test_decision_and_cost_config_validate():
    cfg = policy.CostConfig(
        review_cost=2.0, friction_cost=1.0, decline_cost=15.0, step_up_catch_rate=0.9
    )
    validate(cfg.to_dict(), "decision_policy")
    d = policy.Decision(
        action=policy.Action.STEP_UP,
        probability=0.3,
        amount_cents=11000,
        expected_cost={"approve": 33.0, "step_up": 4.0, "decline": 10.5},
        reasons=[policy.ReasonTrace(layer="L2_policy", rule="amount_over_cap", detail="x")],
    )
    validate(d.to_dict(), "decision_policy")
    assert d.reasons[0].layer == "L2_policy"
    with pytest.raises(ValueError):
        policy.CostConfig(review_cost=-1, friction_cost=1, decline_cost=1, step_up_catch_rate=0.5)
    with pytest.raises(ValueError):
        policy.CostConfig(review_cost=1, friction_cost=1, decline_cost=1, step_up_catch_rate=1.5)


# ------------------------------------------------------------------ results envelope


def test_results_envelope_has_provenance_and_validates(tmp_path):
    env = results.build_envelope(
        task="m1-leaky-vs-honest",
        experiment="01_leaky_vs_honest",
        seed=42,
        config={"split": "time"},
        data_paths=[],
        metrics={"pr_auc": {"value": 0.8, "ci_low": 0.7, "ci_high": 0.9, "n": 1000}},
        preregistration="docs/preregistration/m1-leaky-vs-honest.md",
        limitations=["simulated data only"],
        runtime_seconds=1.25,
    )
    prov = env["provenance"]
    assert set(prov) >= {"git_sha", "config_hash", "data_hash", "seed", "runtime_seconds"}
    assert prov["seed"] == 42 and env["data_kind"] == "simulated"
    out = tmp_path / "r.json"
    results.write_results(out, env)
    assert results.validate_envelope(json.loads(out.read_text())) is None


def test_results_hash_ignores_volatile_fields_only():
    base = {
        "task": "t",
        "experiment": "e",
        "seed": 1,
        "config": {"a": 1},
        "data_paths": [],
        "metrics": {"m": {"value": 1.0}},
        "preregistration": None,
        "limitations": [],
    }
    a = results.build_envelope(**base, runtime_seconds=1.0)
    b = results.build_envelope(**base, runtime_seconds=9.0)
    assert results.results_hash(a) == results.results_hash(b)
    c = results.build_envelope(**{**base, "metrics": {"m": {"value": 2.0}}}, runtime_seconds=1.0)
    assert results.results_hash(a) != results.results_hash(c)


def test_results_envelope_rejects_missing_provenance():
    env = results.build_envelope(
        task="t",
        experiment="e",
        seed=1,
        config={},
        data_paths=[],
        metrics={"m": {"value": 1}},
        preregistration=None,
        limitations=[],
        runtime_seconds=0.1,
    )
    del env["provenance"]["git_sha"]
    with pytest.raises(ValidationError):
        results.validate_envelope(env)


def test_data_hash_changes_with_file_content(tmp_path):
    f = tmp_path / "d.bin"
    f.write_bytes(b"abc")
    h1 = results.data_hash([f])
    f.write_bytes(b"abd")
    assert results.data_hash([f]) != h1


# ------------------------------------------------------------------ 1.1.0: attack variant id


def test_contract_version_is_1_1_0():
    assert CONTRACT_VERSION == "1.1.0"


@pytest.mark.parametrize("variant", [1, 2, 3, 4, 5])
def test_ground_truth_variant_accepts_1_to_5(variant):
    ev = event_dict(agent=True)
    ev["ground_truth"]["variant"] = variant
    validate(ev, "payment_attempt")


@pytest.mark.parametrize("variant", [0, 6, -1, 2.5, "3", None, True])
def test_ground_truth_variant_rejects_everything_else(variant):
    ev = event_dict(agent=True)
    ev["ground_truth"]["variant"] = variant
    with pytest.raises(ValidationError):
        validate(ev, "payment_attempt")


def test_events_without_variant_still_validate():
    ev = event_dict(agent=True)
    assert "variant" not in ev["ground_truth"]
    validate(ev, "payment_attempt")
