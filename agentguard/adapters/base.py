"""What every protocol adapter shares.

An adapter maps the canonical ``contracts.mandate.Mandate`` (intent or cart) to one protocol's
native payload and back, losslessly: ``from_native(to_native(m)) == m``. Fields the protocol
has a place for go there; everything else, plus the canonical Ed25519 signature, travels in one
extension block, ``CRYPTO_FIELD``, which also names the signature algorithm and the canonical
schema version (crypto agility: a new algorithm or schema is a new value here, not a new
adapter). The firewall then checks the *canonical* mandate, so every layer and every test is
protocol-agnostic (ADR-026).

Rejections are clean: an unknown ``schema_version`` raises ``UnknownSchemaVersion``, an
unsupported algorithm ``UnsupportedAlgorithm`` (both from ``contracts.mandate``), and any other
malformed payload a ``ValueError`` (``AdapterError``); never a ``KeyError`` or ``TypeError``.
"""

from __future__ import annotations

import copy
import datetime as dt
from collections.abc import Callable, Mapping
from decimal import Decimal, InvalidOperation
from typing import Any

from contracts import SCHEMA_VERSION
from contracts.mandate import (
    SUPPORTED_ALGS,
    Cart,
    CartItem,
    Intent,
    Mandate,
    Signature,
    UnknownSchemaVersion,
    UnsupportedAlgorithm,
)

CRYPTO_FIELD = "agentguard_auth"
# ISO 4217 minor units for the currencies the simulator and the adapters use.
MINOR_UNITS = {"USD": 2, "EUR": 2, "GBP": 2, "JPY": 0, "INR": 2}


class AdapterError(ValueError):
    """A native payload that cannot be mapped to a canonical mandate."""


def meta_block(
    m: Mandate, adapter_version: str, ext: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """The extension block: canonical identity, schema version and signature (crypto agility),
    plus ``ext``: canonical fields the protocol has no place for."""
    return {
        "ext": dict(ext or {}),
        "schema_version": m.schema_version,
        "adapter_version": adapter_version,
        "mandate_type": m.mandate_type,
        "mandate_id": m.mandate_id,
        "user_id": m.user_id,
        "agent_id": m.agent_id,
        "nonce": m.nonce,
        "issued_at": m.issued_at,
        "expires_at": m.expires_at,
        "alg": m.signature.alg,
        "key_id": m.signature.key_id,
        "sig": m.signature.value,
    }


def check_meta(meta: Any) -> dict[str, Any]:
    if not isinstance(meta, Mapping):
        raise AdapterError(f"missing {CRYPTO_FIELD} block")
    version = meta.get("schema_version")
    if version != SCHEMA_VERSION:
        raise UnknownSchemaVersion(f"schema_version {version!r} not supported ({SCHEMA_VERSION})")
    alg = meta.get("alg")
    if alg not in SUPPORTED_ALGS:
        raise UnsupportedAlgorithm(f"signature alg {alg!r} not supported {SUPPORTED_ALGS}")
    need = (
        "mandate_type",
        "mandate_id",
        "user_id",
        "agent_id",
        "nonce",
        "issued_at",
        "expires_at",
        "key_id",
        "sig",
    )
    missing = [k for k in need if k not in meta]
    if missing:
        raise AdapterError(f"{CRYPTO_FIELD} is missing {missing}")
    if meta["mandate_type"] not in ("intent", "cart"):
        raise AdapterError(f"unknown mandate_type {meta['mandate_type']!r}")
    return dict(meta)


def mandate_from_meta(meta: Mapping[str, Any], intent: Intent | None, cart: Cart | None) -> Mandate:
    return Mandate(
        mandate_type=meta["mandate_type"],
        mandate_id=meta["mandate_id"],
        user_id=meta["user_id"],
        agent_id=meta["agent_id"],
        issued_at=int(meta["issued_at"]),
        expires_at=int(meta["expires_at"]),
        nonce=meta["nonce"],
        signature=Signature(meta["alg"], meta["key_id"], meta["sig"]),
        intent=intent,
        cart=cart,
        schema_version=meta["schema_version"],
    )


def same(label: str, native: Any, canonical: Any) -> None:
    """A value the payload carries twice (natively and canonically) must agree."""
    if native != canonical:
        raise AdapterError(f"{label}: native {native!r} disagrees with the mandate {canonical!r}")


def with_meta(native: Mapping[str, Any], path: tuple[str, ...], **changes: Any) -> dict[str, Any]:
    """Copy of ``native`` with the extension block at ``path`` updated (``None`` deletes)."""
    out = deep(native)
    node = out
    for k in path:
        node = node[k]
    for k, v in changes.items():
        if v is None:
            node.pop(k, None)
        else:
            node[k] = v
    return out


def meta_at(native: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    node: Any = native
    for k in path:
        if not isinstance(node, Mapping) or k not in node:
            raise AdapterError(f"missing {'/'.join(path)}")
        node = node[k]
    return node


# money -------------------------------------------------------------------------------------
def minor_units(currency: str) -> int:
    return MINOR_UNITS.get(currency.upper(), 2)


def cents_to_decimal(cents: int, currency: str) -> str:
    """Integer minor units -> decimal string ("12.34"), exact."""
    q = minor_units(currency)
    d = Decimal(int(cents)).scaleb(-q)
    return f"{d:.{q}f}"


def decimal_to_cents(value: Any, currency: str) -> int:
    """Decimal string or number -> integer minor units; refuses sub-minor-unit precision."""
    try:
        d = Decimal(str(value)).scaleb(minor_units(currency))
    except InvalidOperation as e:
        raise AdapterError(f"not an amount: {value!r}") from e
    if d != d.to_integral_value():
        raise AdapterError(f"amount {value!r} has more precision than {currency} allows")
    return int(d)


# time --------------------------------------------------------------------------------------
def to_iso(ts: int) -> str:
    return dt.datetime.fromtimestamp(int(ts), dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(s: Any) -> int:
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError as e:
        raise AdapterError(f"not an ISO 8601 time: {s!r}") from e
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.UTC)
    return int(t.timestamp())


# canonical pieces --------------------------------------------------------------------------
def item_from(d: Mapping[str, Any]) -> CartItem:
    return CartItem(
        sku=str(d["sku"]),
        name=str(d["name"]),
        category=str(d["category"]),
        quantity=int(d["quantity"]),
        unit_price_cents=int(d["unit_price_cents"]),
    )


def guarded(fn: Callable[..., Mandate]) -> Callable[..., Mandate]:
    """Turn KeyError / TypeError / IndexError from a malformed payload into ``AdapterError``."""

    def wrapper(native: Any) -> Mandate:
        if not isinstance(native, Mapping):
            raise AdapterError("a native payload must be a JSON object")
        try:
            return fn(native)
        except (UnknownSchemaVersion, UnsupportedAlgorithm, AdapterError):
            raise
        except (KeyError, TypeError, IndexError, AttributeError) as e:
            raise AdapterError(f"malformed payload: {e!r}") from e

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


def deep(native: Mapping[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(dict(native))
