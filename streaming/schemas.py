"""Event parsing at the edge of the pipeline: JSON, then the payment_attempt contract.

(Pandera table contracts for bronze/silver/gold come with task m2b-quality.)
"""

from __future__ import annotations

import json
from typing import Any

from contracts.validate import validate


class MalformedEvent(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def parse_event(value: bytes) -> dict[str, Any]:
    try:
        event = json.loads(value)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise MalformedEvent(f"invalid_json: {e.__class__.__name__}") from None
    if not isinstance(event, dict):
        raise MalformedEvent("schema: not an object")
    try:
        validate(event, "payment_attempt")
    except Exception as e:  # jsonschema.ValidationError
        raise MalformedEvent(f"schema: {str(e).splitlines()[0][:200]}") from None
    return event


def serialize(event: dict[str, Any]) -> bytes:
    return json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
