"""Accept a mandate as a ``contracts.mandate.Mandate`` or a dict; anything malformed becomes a
``MandateError`` (the firewall turns that into a decline, never an exception)."""

from __future__ import annotations

from typing import Any

from jsonschema import ValidationError

from contracts.mandate import (
    Mandate,
    UnknownSchemaVersion,
    UnsupportedAlgorithm,
    mandate_from_dict,
)


class MandateError(ValueError):
    """The input is not a well-formed mandate of the expected type."""


def as_mandate(obj: Any, expected_type: str) -> Mandate:
    if isinstance(obj, Mandate):
        m = obj
        if m.mandate_type != expected_type or (
            (m.intent if expected_type == "intent" else m.cart) is None
        ):
            raise MandateError(f"expected an {expected_type} mandate, got {m.mandate_type}")
        return m
    if not isinstance(obj, dict):
        raise MandateError(f"{expected_type} mandate must be a Mandate or dict")
    try:
        m = mandate_from_dict(obj)
    except (ValidationError, UnknownSchemaVersion, UnsupportedAlgorithm, KeyError, TypeError) as e:
        msg = getattr(e, "message", None) or str(e)
        raise MandateError(f"malformed {expected_type} mandate: {msg}") from e
    if m.mandate_type != expected_type:
        raise MandateError(f"expected an {expected_type} mandate, got {m.mandate_type}")
    return m
