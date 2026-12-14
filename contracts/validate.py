"""Schema loading and validation (jsonschema, Draft 2020-12)."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"


@cache
def load_schema(name: str) -> dict:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text())


@cache
def _validator(name: str) -> Draft202012Validator:
    return Draft202012Validator(load_schema(name))


def validate(instance: Any, name: str) -> None:
    """Raise ``jsonschema.ValidationError`` if ``instance`` violates schema ``name``."""
    _validator(name).validate(instance)
