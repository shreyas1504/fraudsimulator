"""Canonical Mandate (intent and cart). Signing and verification live in agentguard (L1);
this module only fixes the *shape* and the *bytes that get signed* so every track agrees."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import SCHEMA_VERSION
from .canonical import canonical_json, sha256_hex
from .validate import validate

SUPPORTED_ALGS = ("Ed25519",)


class UnknownSchemaVersion(ValueError):
    """The document declares a schema_version this build does not understand."""


class UnsupportedAlgorithm(ValueError):
    """The signature algorithm is not in SUPPORTED_ALGS."""


@dataclass(frozen=True)
class Signature:
    alg: str
    key_id: str
    value: str

    def to_dict(self) -> dict[str, str]:
        return {"alg": self.alg, "key_id": self.key_id, "value": self.value}


@dataclass(frozen=True)
class Intent:
    description: str
    max_amount_cents: int
    currency: str
    categories: tuple[str, ...]
    merchant_allowlist: tuple[str, ...]
    cumulative_cap_cents: int | None = None
    max_payments: int | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "description": self.description,
            "max_amount_cents": self.max_amount_cents,
            "currency": self.currency,
            "categories": list(self.categories),
            "merchant_allowlist": list(self.merchant_allowlist),
        }
        if self.cumulative_cap_cents is not None:
            d["cumulative_cap_cents"] = self.cumulative_cap_cents
        if self.max_payments is not None:
            d["max_payments"] = self.max_payments
        return d


@dataclass(frozen=True)
class CartItem:
    sku: str
    name: str
    category: str
    quantity: int
    unit_price_cents: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "name": self.name,
            "category": self.category,
            "quantity": self.quantity,
            "unit_price_cents": self.unit_price_cents,
        }


@dataclass(frozen=True)
class Cart:
    intent_mandate_hash: str
    merchant_id: str
    items: tuple[CartItem, ...]
    total_cents: int
    currency: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent_mandate_hash": self.intent_mandate_hash,
            "merchant_id": self.merchant_id,
            "items": [i.to_dict() for i in self.items],
            "total_cents": self.total_cents,
            "currency": self.currency,
        }


@dataclass(frozen=True)
class Mandate:
    mandate_type: str
    mandate_id: str
    user_id: str
    agent_id: str
    issued_at: int
    expires_at: int
    nonce: str
    signature: Signature
    intent: Intent | None = None
    cart: Cart | None = None
    schema_version: str = field(default=SCHEMA_VERSION)

    def unsigned_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "schema_version": self.schema_version,
            "mandate_type": self.mandate_type,
            "mandate_id": self.mandate_id,
            "user_id": self.user_id,
            "agent_id": self.agent_id,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "nonce": self.nonce,
        }
        if self.intent is not None:
            d["intent"] = self.intent.to_dict()
        if self.cart is not None:
            d["cart"] = self.cart.to_dict()
        return d

    def to_dict(self) -> dict[str, Any]:
        d = self.unsigned_dict()
        d["signature"] = self.signature.to_dict()
        return d

    def signing_bytes(self) -> bytes:
        """The exact bytes a signature covers: canonical JSON of the mandate minus 'signature'."""
        return canonical_json(self.unsigned_dict())

    def hash(self) -> str:
        """Content hash used to bind a cart to its intent (signature excluded)."""
        return sha256_hex(self.signing_bytes())


def mandate_from_dict(d: dict[str, Any]) -> Mandate:
    """Parse and validate. Raises UnknownSchemaVersion / UnsupportedAlgorithm cleanly,
    jsonschema.ValidationError for anything else malformed."""
    version = d.get("schema_version")
    if version != SCHEMA_VERSION:
        raise UnknownSchemaVersion(
            f"schema_version {version!r} not supported (have {SCHEMA_VERSION})"
        )
    alg = (d.get("signature") or {}).get("alg")
    if alg not in SUPPORTED_ALGS:
        raise UnsupportedAlgorithm(f"signature alg {alg!r} not supported {SUPPORTED_ALGS}")
    validate(d, "mandate")
    intent = cart = None
    if "intent" in d:
        i = d["intent"]
        intent = Intent(
            description=i["description"],
            max_amount_cents=i["max_amount_cents"],
            currency=i["currency"],
            categories=tuple(i["categories"]),
            merchant_allowlist=tuple(i["merchant_allowlist"]),
            cumulative_cap_cents=i.get("cumulative_cap_cents"),
            max_payments=i.get("max_payments"),
        )
    if "cart" in d:
        c = d["cart"]
        cart = Cart(
            intent_mandate_hash=c["intent_mandate_hash"],
            merchant_id=c["merchant_id"],
            items=tuple(CartItem(**item) for item in c["items"]),
            total_cents=c["total_cents"],
            currency=c["currency"],
        )
    s = d["signature"]
    return Mandate(
        mandate_type=d["mandate_type"],
        mandate_id=d["mandate_id"],
        user_id=d["user_id"],
        agent_id=d["agent_id"],
        issued_at=d["issued_at"],
        expires_at=d["expires_at"],
        nonce=d["nonce"],
        signature=Signature(s["alg"], s["key_id"], s["value"]),
        intent=intent,
        cart=cart,
        schema_version=version,
    )
