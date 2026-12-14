"""x402 adapter (HTTP 402 payments).

Verified against x402Version 2 (protocol version 2; spec v2.0 dated 2025-12-09) in the
canonical repo github.com/x402-foundation/x402 (HEAD 7150f11, spec files last changed in
19b059c on 2026-12-09; SDK tags npm @x402/* v2.34.0, 2026-12-10) on 2026-12-14:
specs/x402-specification-v2.md, specs/transports-v2/http.md, specs/schemes/exact/
scheme_exact_evm.md and specs/schemes/upto/. github.com/coinbase/x402 is now a development fork.

Mapping:
- canonical **cart** -> ``PaymentPayload`` (sent base64-encoded in the ``PAYMENT-SIGNATURE``
  header): ``accepted`` is the chosen ``exact`` PaymentRequirements (``amount``, ``asset``,
  ``payTo``, ``maxTimeoutSeconds``), ``payload.authorization`` the transfer (``from``, ``to``,
  ``value``, ``validAfter``, ``validBefore``, ``nonce``) and ``payload.signature`` the signature.
- canonical **intent** -> ``PaymentRequired`` with one ``upto`` requirement per allowed merchant
  (``amount`` = the per-payment ceiling). x402 has no user-signed intent or budget (client budget
  management is out of the spec's scope), so this is the adapter's own reading, not an x402
  message a server would send.

Simplified:
- ``network`` is ``agentguard:simulated`` (CAIP-2 syntax) and ``asset`` the ISO 4217 code (the v2
  spec allows ISO codes for fiat); ``amount`` and ``value`` are integer minor units as strings.
- ``payload.signature`` carries the canonical Ed25519 signature, not an EIP-712 / EIP-3009
  signature; it must equal ``agentguard_auth.sig``. ``authorization.nonce`` is the 32-byte
  SHA-256 of the canonical nonce.
- Line items, categories, the intent binding hash, the intent description's categories,
  the cumulative cap and the payment count have no x402 field; they travel in
  ``extensions.agentguard_auth.ext``.
- SettlementResponse (``PAYMENT-RESPONSE``) and the Permit2 variant are not modelled.
"""

from __future__ import annotations

import hashlib
from typing import Any

from agentguard.adapters.base import (
    CRYPTO_FIELD,
    AdapterError,
    check_meta,
    deep,
    guarded,
    item_from,
    mandate_from_meta,
    meta_at,
    meta_block,
    same,
    with_meta,
)
from contracts.mandate import Cart, Intent, Mandate

PROTOCOL = "x402"
ADAPTER_VERSION = "1.0.0"
X402_VERSION = 2
NETWORK = "agentguard:simulated"
SPEC = {
    "name": "x402",
    "version": "x402Version 2",
    "verified_on": "2026-12-14",
    "urls": [
        "https://github.com/x402-foundation/x402/blob/main/specs/x402-specification-v2.md",
        "https://github.com/x402-foundation/x402/blob/main/specs/transports-v2/http.md",
    ],
    "simplified": [
        "network agentguard:simulated, asset = ISO 4217 code, amounts in minor units",
        "payload.signature is the canonical Ed25519 signature, not EIP-712/EIP-3009",
        "authorization.nonce = SHA-256 of the canonical nonce",
        "SettlementResponse and Permit2 not modelled",
    ],
    "no_equivalent": [
        "user-signed intent with a spending ceiling (mapped to an upto PaymentRequired)",
        "cumulative cap and payment count across requests",
        "line items and categories",
    ],
}
META = ("extensions", CRYPTO_FIELD)


def _nonce32(nonce: str) -> str:
    return "0x" + hashlib.sha256(nonce.encode()).hexdigest()


def to_native(m: Mandate) -> dict[str, Any]:
    timeout = m.expires_at - m.issued_at
    if m.intent is not None:
        i = m.intent
        ext = {
            "categories": list(i.categories),
            "cumulative_cap_cents": i.cumulative_cap_cents,
            "max_payments": i.max_payments,
            "currency": i.currency,
        }
        if not i.merchant_allowlist:  # no requirement to carry the ceiling
            ext["max_amount_cents"] = i.max_amount_cents
        return {
            "x402Version": X402_VERSION,
            "resource": {
                "url": f"https://agentguard.example/intents/{m.mandate_id}",
                "description": i.description,
            },
            "accepts": [
                {
                    "scheme": "upto",
                    "network": NETWORK,
                    "amount": str(i.max_amount_cents),
                    "asset": i.currency,
                    "payTo": merchant,
                    "maxTimeoutSeconds": timeout,
                }
                for merchant in i.merchant_allowlist
            ],
            "extensions": {CRYPTO_FIELD: meta_block(m, ADAPTER_VERSION, ext)},
        }
    if m.cart is None:
        raise AdapterError("a mandate needs an intent or a cart")
    c = m.cart
    ext = {"intent_mandate_hash": c.intent_mandate_hash, "items": [x.to_dict() for x in c.items]}
    return {
        "x402Version": X402_VERSION,
        "resource": {
            "url": f"https://{c.merchant_id}/checkout",
            "description": "; ".join(f"{x.quantity} x {x.name}" for x in c.items),
        },
        "accepted": {
            "scheme": "exact",
            "network": NETWORK,
            "amount": str(c.total_cents),
            "asset": c.currency,
            "payTo": c.merchant_id,
            "maxTimeoutSeconds": timeout,
        },
        "payload": {
            "signature": m.signature.value,
            "authorization": {
                "from": m.user_id,
                "to": c.merchant_id,
                "value": str(c.total_cents),
                "validAfter": str(m.issued_at),
                "validBefore": str(m.expires_at),
                "nonce": _nonce32(m.nonce),
            },
        },
        "extensions": {CRYPTO_FIELD: meta_block(m, ADAPTER_VERSION, ext)},
    }


def _int(s: Any, label: str) -> int:
    if not isinstance(s, str) or not s.isdigit():
        raise AdapterError(f"{label} must be a string of digits, got {s!r}")
    return int(s)


@guarded
def from_native(native: dict[str, Any]) -> Mandate:
    if native.get("x402Version") != X402_VERSION:
        raise AdapterError(f"x402Version {native.get('x402Version')!r} != {X402_VERSION}")
    meta = check_meta(meta_at(native, META))
    ext = meta.get("ext", {})
    timeout = meta["expires_at"] - meta["issued_at"]
    if "accepts" in native:
        same("mandate_type", "intent", meta["mandate_type"])
        acc = native["accepts"]
        amounts = {_int(a["amount"], "amount") for a in acc}
        if len(amounts) > 1:
            raise AdapterError("an intent's requirements must share one ceiling")
        for a in acc:
            same("scheme", a["scheme"], "upto")
            same("asset", a["asset"], ext["currency"])
            same("maxTimeoutSeconds", a["maxTimeoutSeconds"], timeout)
        ceiling = amounts.pop() if amounts else int(ext["max_amount_cents"])
        intent = Intent(
            description=native["resource"]["description"],
            max_amount_cents=ceiling,
            currency=ext["currency"],
            categories=tuple(ext["categories"]),
            merchant_allowlist=tuple(a["payTo"] for a in acc),
            cumulative_cap_cents=ext["cumulative_cap_cents"],
            max_payments=ext["max_payments"],
        )
        return mandate_from_meta(meta, intent, None)
    if "accepted" in native:
        same("mandate_type", "cart", meta["mandate_type"])
        acc, pay = native["accepted"], native["payload"]
        auth = pay["authorization"]
        same("payload.signature", pay["signature"], meta["sig"])
        same("authorization.from", auth["from"], meta["user_id"])
        same("authorization.validAfter", _int(auth["validAfter"], "validAfter"), meta["issued_at"])
        same(
            "authorization.validBefore",
            _int(auth["validBefore"], "validBefore"),
            meta["expires_at"],
        )
        same("authorization.nonce", auth["nonce"], _nonce32(meta["nonce"]))
        same("accepted.scheme", acc["scheme"], "exact")
        same("accepted.payTo", acc["payTo"], auth["to"])
        same("accepted.maxTimeoutSeconds", acc["maxTimeoutSeconds"], timeout)
        value = _int(auth["value"], "authorization.value")
        same("accepted.amount", _int(acc["amount"], "accepted.amount"), value)
        cart = Cart(
            intent_mandate_hash=ext["intent_mandate_hash"],
            merchant_id=auth["to"],
            items=tuple(item_from(x) for x in ext["items"]),
            total_cents=value,
            currency=acc["asset"],
        )
        return mandate_from_meta(meta, None, cart)
    raise AdapterError("neither a PaymentRequired (accepts) nor a PaymentPayload (accepted)")


# test hooks shared by every adapter -------------------------------------------------------
def get_meta(native: dict[str, Any]) -> dict[str, Any]:
    return dict(meta_at(native, META))


def set_meta(native: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return with_meta(native, META, **changes)


def drop_signature(native: dict[str, Any]) -> dict[str, Any]:
    out = set_meta(native, sig=None)
    out.get("payload", {}).pop("signature", None)
    return out


def tamper_amount(native: dict[str, Any], delta_cents: int) -> dict[str, Any]:
    """Raise the transfer value (and the requirement it claims to satisfy, consistently)."""
    out = deep(native)
    v = int(out["payload"]["authorization"]["value"]) + delta_cents
    out["payload"]["authorization"]["value"] = str(v)
    out["accepted"]["amount"] = str(v)
    return out
