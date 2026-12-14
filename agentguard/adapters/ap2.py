"""AP2 (Agent Payments Protocol) adapter.

Verified against AP2 v0.2.0 (github.com/google-agentic-commerce/AP2, tag v0.2.0, commit b4587ac,
released 2026-04-28; HEAD e1ea56d read) on 2026-12-14: docs/ap2/specification.md,
docs/ap2/payment_mandate.md and code/sdk/schemas/ap2/*.json. v0.2 replaced v0.1's IntentMandate
and CartMandate with SD-JWT mandates; this adapter follows v0.2.

Mapping:
- canonical **intent** -> Open Payment Mandate (``vct`` ``mandate.payment.open.1``):
  ``payment.amount_range.max`` is the per-payment ceiling (integer minor units),
  ``payment.allowed_payees`` the merchant allowlist, ``payment.budget`` the cumulative cap and
  ``payment.agent_recurrence.max_occurrences`` the payment count; plus the matching Open
  Checkout Mandate (``checkout.allowed_merchants``).
- canonical **cart** -> Payment Mandate (``mandate.payment.1``: ``payee``, ``payment_amount``,
  ``transaction_id``) with its Checkout Mandate (``mandate.checkout.1``); ``transaction_id`` and
  ``checkout_hash`` are the hash of the checkout contents.

Simplified:
- SD-JWT / KB-JWT envelopes and ES256 signatures are not produced or verified; the mandates are
  carried as plain claim objects and the canonical Ed25519 signature travels in
  ``agentguard_auth`` (the firewall's L1 verifies it).
- ``checkout_jwt`` (a merchant-signed JWT) is replaced by the unsigned checkout object
  ``checkout``; ``checkout_hash`` is base64url SHA-256 of its canonical JSON.
- ``payment.budget.max`` is written in integer minor units like ``amount_range`` (the v0.2
  schema types it as a number and the docs example uses ``1000.00``: ambiguous in the spec).
- ``payment_instrument`` is a fixed simulated instrument; ``cnf`` key binding, ``risk_data``,
  ``pisp`` and receipts are not modelled.
- The intent's free-text description and categories have no AP2 field; they travel in
  ``agentguard_auth.ext``.
"""

from __future__ import annotations

import base64
import hashlib
from typing import Any

from agentguard.adapters.base import (
    CRYPTO_FIELD,
    AdapterError,
    check_meta,
    deep,
    guarded,
    mandate_from_meta,
    meta_at,
    meta_block,
    same,
    with_meta,
)
from contracts.canonical import canonical_json
from contracts.mandate import Cart, CartItem, Intent, Mandate

PROTOCOL = "ap2"
ADAPTER_VERSION = "1.0.0"
SPEC = {
    "name": "AP2 (Agent Payments Protocol)",
    "version": "v0.2.0",
    "verified_on": "2026-12-14",
    "urls": [
        "https://github.com/google-agentic-commerce/AP2/tree/v0.2.0",
        "https://github.com/google-agentic-commerce/AP2/blob/v0.2.0/docs/ap2/specification.md",
    ],
    "simplified": [
        "SD-JWT/KB-JWT envelopes and ES256 not produced; canonical Ed25519 in agentguard_auth",
        "checkout_jwt replaced by the unsigned checkout object; checkout_hash over its JSON",
        "payment.budget.max in integer minor units (the spec is ambiguous: number vs minor units)",
        "payment_instrument fixed; cnf, risk_data, pisp and receipts not modelled",
    ],
    "no_equivalent": [],  # the open Payment Mandate is a user-signed intent with a ceiling
}
VCT_OPEN_PAYMENT = "mandate.payment.open.1"
VCT_OPEN_CHECKOUT = "mandate.checkout.open.1"
VCT_PAYMENT = "mandate.payment.1"
VCT_CHECKOUT = "mandate.checkout.1"
INSTRUMENT = {"id": "agentguard-sim", "type": "simulated", "description": "simulated instrument"}
META = (CRYPTO_FIELD,)


def _merchants(ids) -> list[dict[str, str]]:
    return [{"id": m, "name": m} for m in ids]


def _checkout_hash(checkout: dict[str, Any]) -> str:
    digest = hashlib.sha256(canonical_json(checkout)).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def to_native(m: Mandate) -> dict[str, Any]:
    if m.intent is not None:
        i = m.intent
        constraints: list[dict[str, Any]] = [
            {"type": "payment.amount_range", "currency": i.currency, "max": i.max_amount_cents},
            {"type": "payment.allowed_payees", "allowed": _merchants(i.merchant_allowlist)},
        ]
        if i.cumulative_cap_cents is not None:
            constraints.append(
                {"type": "payment.budget", "max": i.cumulative_cap_cents, "currency": i.currency}
            )
        if i.max_payments is not None:
            constraints.append(
                {
                    "type": "payment.agent_recurrence",
                    "frequency": "ON_DEMAND",
                    "max_occurrences": i.max_payments,
                }
            )
        ext = {"description": i.description, "categories": list(i.categories)}
        return {
            "vct": VCT_OPEN_PAYMENT,
            "constraints": constraints,
            "iat": m.issued_at,
            "exp": m.expires_at,
            "open_checkout_mandate": {
                "vct": VCT_OPEN_CHECKOUT,
                "constraints": [
                    {
                        "type": "checkout.allowed_merchants",
                        "allowed": _merchants(i.merchant_allowlist),
                    }
                ],
                "iat": m.issued_at,
                "exp": m.expires_at,
            },
            CRYPTO_FIELD: meta_block(m, ADAPTER_VERSION, ext),
        }
    if m.cart is None:
        raise AdapterError("a mandate needs an intent or a cart")
    c = m.cart
    checkout = {
        "merchant": {"id": c.merchant_id, "name": c.merchant_id},
        "line_items": [
            {
                "id": x.sku,
                "title": x.name,
                "quantity": x.quantity,
                "unit_amount": x.unit_price_cents,
            }
            for x in c.items
        ],
        "total": {"amount": c.total_cents, "currency": c.currency},
    }
    h = _checkout_hash(checkout)
    ext = {
        "intent_mandate_hash": c.intent_mandate_hash,
        "categories": [x.category for x in c.items],
    }
    return {
        "vct": VCT_PAYMENT,
        "transaction_id": h,
        "payee": {"id": c.merchant_id, "name": c.merchant_id},
        "payment_amount": {"amount": c.total_cents, "currency": c.currency},
        "payment_instrument": dict(INSTRUMENT),
        "iat": m.issued_at,
        "exp": m.expires_at,
        "checkout_mandate": {
            "vct": VCT_CHECKOUT,
            "checkout": checkout,
            "checkout_hash": h,
            "iat": m.issued_at,
            "exp": m.expires_at,
        },
        CRYPTO_FIELD: meta_block(m, ADAPTER_VERSION, ext),
    }


def _constraint(constraints, kind: str) -> dict[str, Any] | None:
    found = [c for c in constraints if c.get("type") == kind]
    if len(found) > 1:
        raise AdapterError(f"constraint {kind} appears {len(found)} times")
    return found[0] if found else None


@guarded
def from_native(native: dict[str, Any]) -> Mandate:
    meta = check_meta(native.get(CRYPTO_FIELD))
    ext = meta.get("ext", {})
    same("iat", native["iat"], meta["issued_at"])
    same("exp", native["exp"], meta["expires_at"])
    vct = native.get("vct")
    if vct == VCT_OPEN_PAYMENT:
        same("mandate_type", "intent", meta["mandate_type"])
        cs = native["constraints"]
        rng = _constraint(cs, "payment.amount_range")
        payees = _constraint(cs, "payment.allowed_payees")
        if rng is None or payees is None:
            raise AdapterError("open payment mandate needs amount_range and allowed_payees")
        budget = _constraint(cs, "payment.budget")
        rec = _constraint(cs, "payment.agent_recurrence")
        intent = Intent(
            description=ext["description"],
            max_amount_cents=int(rng["max"]),
            currency=rng["currency"],
            categories=tuple(ext["categories"]),
            merchant_allowlist=tuple(p["id"] for p in payees["allowed"]),
            cumulative_cap_cents=None if budget is None else int(budget["max"]),
            max_payments=None if rec is None else int(rec["max_occurrences"]),
        )
        return mandate_from_meta(meta, intent, None)
    if vct == VCT_PAYMENT:
        same("mandate_type", "cart", meta["mandate_type"])
        co = native["checkout_mandate"]
        checkout = co["checkout"]
        h = _checkout_hash(checkout)
        same("checkout_hash", co["checkout_hash"], h)
        same("transaction_id", native["transaction_id"], h)
        cats = ext["categories"]
        lines = checkout["line_items"]
        if len(cats) != len(lines):
            raise AdapterError("categories do not line up with line_items")
        items = tuple(
            CartItem(x["id"], x["title"], cat, int(x["quantity"]), int(x["unit_amount"]))
            for x, cat in zip(lines, cats, strict=True)
        )
        amount = native["payment_amount"]
        cart = Cart(
            intent_mandate_hash=ext["intent_mandate_hash"],
            merchant_id=native["payee"]["id"],
            items=items,
            total_cents=int(amount["amount"]),
            currency=amount["currency"],
        )
        return mandate_from_meta(meta, None, cart)
    raise AdapterError(f"unsupported AP2 vct {vct!r}")


# test hooks shared by every adapter -------------------------------------------------------
def get_meta(native: dict[str, Any]) -> dict[str, Any]:
    return dict(meta_at(native, META))


def set_meta(native: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return with_meta(native, META, **changes)


def drop_signature(native: dict[str, Any]) -> dict[str, Any]:
    return set_meta(native, sig=None)


def tamper_amount(native: dict[str, Any], delta_cents: int) -> dict[str, Any]:
    """Raise the amount the protocol would actually charge (``payment_amount``)."""
    out = deep(native)
    out["payment_amount"]["amount"] += delta_cents
    return out
