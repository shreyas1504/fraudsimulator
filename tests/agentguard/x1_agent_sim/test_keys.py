"""Acceptance 4: Ed25519 signatures and cart-to-intent hash binding."""

from __future__ import annotations

import dataclasses

import pytest

from agentguard.mandate_keys import (
    b64url_decode,
    b64url_encode,
    generate_keypair,
    keypair_from_seed,
    sign_mandate,
    verify_mandate,
)
from contracts.mandate import Intent, Mandate, Signature, mandate_from_dict


def _unsigned_intent(user_id: str = "user-1") -> Mandate:
    return Mandate(
        mandate_type="intent",
        mandate_id="m-1",
        user_id=user_id,
        agent_id="agent-1",
        issued_at=1_767_225_600,
        expires_at=1_767_229_200,
        nonce="0123456789abcdef0123",
        signature=Signature("Ed25519", "pending", "pending"),
        intent=Intent(
            description="buy a novel",
            max_amount_cents=5_000,
            currency="USD",
            categories=("books",),
            merchant_allowlist=("bookhaven.example",),
        ),
    )


def test_b64url_round_trip_is_unpadded():
    raw = bytes(range(33))
    enc = b64url_encode(raw)
    assert "=" not in enc
    assert b64url_decode(enc) == raw


def test_sign_then_verify_with_the_signers_public_key():
    kp = generate_keypair()
    signed = sign_mandate(_unsigned_intent(), kp)
    assert signed.signature.alg == "Ed25519"
    assert signed.signature.key_id == kp.key_id
    assert verify_mandate(signed, kp.public_bytes)
    # survives a round trip through the contract parser
    assert verify_mandate(mandate_from_dict(signed.to_dict()), kp.public_bytes)


def test_verification_fails_with_another_key_or_any_field_change():
    kp, other = generate_keypair(), generate_keypair()
    signed = sign_mandate(_unsigned_intent(), kp)
    assert not verify_mandate(signed, other.public_bytes)
    bumped = dataclasses.replace(
        signed, intent=dataclasses.replace(signed.intent, max_amount_cents=999_999)
    )
    assert not verify_mandate(bumped, kp.public_bytes)
    assert not verify_mandate(dataclasses.replace(signed, nonce="f" * 20), kp.public_bytes)


def test_garbage_signature_does_not_raise():
    kp = generate_keypair()
    signed = sign_mandate(_unsigned_intent(), kp)
    for value in ("", "!!notbase64!!", b64url_encode(b"short")):
        bad = dataclasses.replace(signed, signature=Signature("Ed25519", kp.key_id, value))
        assert verify_mandate(bad, kp.public_bytes) is False
    assert verify_mandate(signed, b"not a key") is False


def test_seeded_keys_are_deterministic_and_seed_length_checked():
    a, b = keypair_from_seed(b"\x01" * 32), keypair_from_seed(b"\x01" * 32)
    assert a.public_bytes == b.public_bytes and a.key_id == b.key_id
    assert keypair_from_seed(b"\x02" * 32).public_bytes != a.public_bytes
    with pytest.raises(ValueError):
        keypair_from_seed(b"short")


def test_simulated_mandates_verify_and_carts_bind_to_their_intent(mixed_sessions):
    benign = [s for s in mixed_sessions if not s.is_attack]
    assert benign
    for s in benign:
        pk = s.user_public_key
        assert verify_mandate(s.intent, pk)
        for sub in s.submissions:
            assert verify_mandate(sub.cart, pk)
            assert sub.cart.cart.intent_mandate_hash == s.intent.hash()
            assert sub.cart.user_id == s.intent.user_id


def test_non_canonical_signature_encoding_is_rejected():
    """The last base64url character carries padding bits; a different string that decodes to
    the same bytes must not verify (one signature, one encoding)."""
    kp = generate_keypair()
    signed = sign_mandate(_unsigned_intent(), kp)
    value = signed.signature.value
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    twins = [
        value[:-1] + c
        for c in alphabet
        if c != value[-1] and b64url_decode(value[:-1] + c) == b64url_decode(value)
    ]
    assert twins, "expected padding-bit twins for a 64-byte signature"
    for t in twins:
        bad = dataclasses.replace(signed, signature=Signature("Ed25519", kp.key_id, t))
        assert verify_mandate(bad, kp.public_bytes) is False
