"""Agentic Commerce Protocol (ACP) adapter.

Verified against ACP spec version 2026-04-17 (github.com/agentic-commerce-protocol/
agentic-commerce-protocol, folder spec/2026-04-17/, last changed in 17adf49 on 2026-06-15; HEAD
7fdd78d read; the repo has no git tags, versions are dated folders) on 2026-12-14:
openapi/openapi.agentic_checkout.yaml, openapi/openapi.delegate_payment.yaml,
rfcs/rfc.agentic_checkout.md and rfcs/rfc.delegate_payment.md.

Mapping:
- canonical **cart** -> ``CheckoutSession`` (status ``ready_for_payment``): ``line_items``
  (``id``, ``item`` {``id``, ``name``}, ``quantity``, ``unit_amount``, ``totals``), ``totals``
  (the ``total`` entry is the amount charged), ``currency``, ``expires_at``, ``protocol.version``.
- canonical **intent** -> a delegated-payment ``allowance`` (``reason`` ``one_time``,
  ``max_amount``, ``currency``, ``checkout_session_id``, ``merchant_id``, ``expires_at``): the
  closest ACP object to a spending ceiling. It is PSP-tokenised and bound to one session and one
  merchant, not signed by the user; there is no multi-purchase intent in ACP.

Simplified:
- Amounts are integer minor units and ``currency`` lowercase ISO 4217, as in the spec.
- ``fulfillment_options``, ``messages``, ``links`` and ``capabilities`` are present but empty;
  buyer, fulfillment, discounts, taxes and payment handlers are not modelled.
- The canonical Ed25519 signature travels in ``metadata.agentguard_auth`` rather than the
  optional ``Signature`` / ``Timestamp`` request headers.
- The allowance holds one ``merchant_id``; further allowed merchants, the description,
  categories, the cumulative cap and the payment count travel in ``agentguard_auth.ext``, as do
  the cart's merchant and intent binding hash (a checkout session is the merchant's own API).
"""

from __future__ import annotations

from typing import Any

from agentguard.adapters.base import (
    CRYPTO_FIELD,
    AdapterError,
    check_meta,
    deep,
    from_iso,
    guarded,
    mandate_from_meta,
    meta_at,
    meta_block,
    same,
    to_iso,
    with_meta,
)
from contracts.mandate import Cart, CartItem, Intent, Mandate

PROTOCOL = "acp"
ADAPTER_VERSION = "1.0.0"
ACP_VERSION = "2026-04-17"
SPEC = {
    "name": "Agentic Commerce Protocol (ACP)",
    "version": ACP_VERSION,
    "verified_on": "2026-12-14",
    "urls": [
        "https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/tree/main/spec/2026-04-17",
        "https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/main/rfcs/rfc.delegate_payment.md",
    ],
    "simplified": [
        "fulfillment_options, messages, links, capabilities empty; buyer, fulfillment, "
        "discounts, taxes and payment handlers not modelled",
        "canonical Ed25519 signature in metadata.agentguard_auth, not the Signature header",
        "allowance holds one merchant_id; the rest of the allowlist travels in ext",
    ],
    "no_equivalent": [
        "user-signed multi-purchase intent (the allowance is one-time, PSP-tokenised)",
        "cumulative cap and payment count",
        "merchant identity inside a checkout session (it is the merchant's own API)",
    ],
}
META = ("metadata", CRYPTO_FIELD)


def _total(amount: int) -> list[dict[str, Any]]:
    return [{"type": "total", "display_text": "Total", "amount": amount}]


def _currency_out(c: str) -> tuple[str, dict[str, Any]]:
    """ACP wants lowercase; keep the original only if lowercasing would lose it."""
    return c.lower(), ({} if c == c.upper() else {"currency": c})


def to_native(m: Mandate) -> dict[str, Any]:
    if m.intent is not None:
        i = m.intent
        cur, extra = _currency_out(i.currency)
        allow = list(i.merchant_allowlist)
        ext = {
            "description": i.description,
            "categories": list(i.categories),
            "more_merchants": allow[1:],
            "cumulative_cap_cents": i.cumulative_cap_cents,
            "max_payments": i.max_payments,
            "has_merchant": bool(allow),
            **extra,
        }
        return {
            "allowance": {
                "reason": "one_time",
                "max_amount": i.max_amount_cents,
                "currency": cur,
                "checkout_session_id": m.mandate_id,
                "merchant_id": allow[0] if allow else "",
                "expires_at": to_iso(m.expires_at),
            },
            "metadata": {CRYPTO_FIELD: meta_block(m, ADAPTER_VERSION, ext)},
        }
    if m.cart is None:
        raise AdapterError("a mandate needs an intent or a cart")
    c = m.cart
    cur, extra = _currency_out(c.currency)
    ext = {
        "merchant_id": c.merchant_id,
        "intent_mandate_hash": c.intent_mandate_hash,
        "categories": [x.category for x in c.items],
        **extra,
    }
    return {
        "id": m.mandate_id,
        "status": "ready_for_payment",
        "currency": cur,
        "line_items": [
            {
                "id": x.sku,
                "item": {"id": x.sku, "name": x.name},
                "quantity": x.quantity,
                "unit_amount": x.unit_price_cents,
                "totals": _total(x.quantity * x.unit_price_cents),
            }
            for x in c.items
        ],
        "totals": _total(c.total_cents),
        "fulfillment_options": [],
        "messages": [],
        "links": [],
        "capabilities": {},
        "protocol": {"version": ACP_VERSION},
        "expires_at": to_iso(m.expires_at),
        "metadata": {CRYPTO_FIELD: meta_block(m, ADAPTER_VERSION, ext)},
    }


def _currency_in(native_cur: str, ext: dict[str, Any]) -> str:
    original = ext.get("currency")
    if original is not None:
        same("currency", native_cur, original.lower())
        return original
    return native_cur.upper()


@guarded
def from_native(native: dict[str, Any]) -> Mandate:
    meta = check_meta(meta_at(native, META))
    ext = meta.get("ext", {})
    if "allowance" in native:
        same("mandate_type", "intent", meta["mandate_type"])
        a = native["allowance"]
        same("allowance.reason", a["reason"], "one_time")
        same("allowance.checkout_session_id", a["checkout_session_id"], meta["mandate_id"])
        same("allowance.expires_at", from_iso(a["expires_at"]), meta["expires_at"])
        first = [a["merchant_id"]] if ext["has_merchant"] else []
        intent = Intent(
            description=ext["description"],
            max_amount_cents=int(a["max_amount"]),
            currency=_currency_in(a["currency"], ext),
            categories=tuple(ext["categories"]),
            merchant_allowlist=tuple(first + list(ext["more_merchants"])),
            cumulative_cap_cents=ext["cumulative_cap_cents"],
            max_payments=ext["max_payments"],
        )
        return mandate_from_meta(meta, intent, None)
    if "line_items" in native:
        same("mandate_type", "cart", meta["mandate_type"])
        same("id", native["id"], meta["mandate_id"])
        same("expires_at", from_iso(native["expires_at"]), meta["expires_at"])
        totals = [t for t in native["totals"] if t.get("type") == "total"]
        if len(totals) != 1:
            raise AdapterError("a checkout session needs exactly one 'total' entry")
        lines, cats = native["line_items"], ext["categories"]
        if len(lines) != len(cats):
            raise AdapterError("categories do not line up with line_items")
        items = tuple(
            CartItem(x["id"], x["item"]["name"], cat, int(x["quantity"]), int(x["unit_amount"]))
            for x, cat in zip(lines, cats, strict=True)
        )
        cart = Cart(
            intent_mandate_hash=ext["intent_mandate_hash"],
            merchant_id=ext["merchant_id"],
            items=items,
            total_cents=int(totals[0]["amount"]),
            currency=_currency_in(native["currency"], ext),
        )
        return mandate_from_meta(meta, None, cart)
    raise AdapterError("neither an allowance nor a checkout session")


# test hooks shared by every adapter -------------------------------------------------------
def get_meta(native: dict[str, Any]) -> dict[str, Any]:
    return dict(meta_at(native, META))


def set_meta(native: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return with_meta(native, META, **changes)


def drop_signature(native: dict[str, Any]) -> dict[str, Any]:
    return set_meta(native, sig=None)


def tamper_amount(native: dict[str, Any], delta_cents: int) -> dict[str, Any]:
    """Raise the session's ``total`` (the amount the PSP would charge)."""
    out = deep(native)
    for t in out["totals"]:
        if t.get("type") == "total":
            t["amount"] += delta_cents
    return out
