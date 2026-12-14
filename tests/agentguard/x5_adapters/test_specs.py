"""Acceptance 4: each adapter states the spec version and date it was verified against, which
fields are simplified, and carries a semver plus the crypto-agility field."""

from __future__ import annotations

import datetime as dt
import re

from agentguard.adapters.base import CRYPTO_FIELD

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def test_each_adapter_records_what_spec_was_verified_and_when(adapter):
    spec = adapter.SPEC
    assert spec["name"] and spec["version"]
    day = dt.date.fromisoformat(spec["verified_on"])
    assert dt.date(2026, 1, 1) <= day <= dt.date(2027, 12, 31)
    assert spec["urls"] and all(u.startswith("https://") for u in spec["urls"])
    assert spec["simplified"] and all(isinstance(x, str) and x for x in spec["simplified"])
    doc = adapter.__doc__ or ""
    assert spec["version"] in doc and spec["verified_on"] in doc and "Simplified" in doc


def test_semver_and_crypto_agility_field(adapter, benign):
    assert SEMVER.match(adapter.ADAPTER_VERSION)
    native = adapter.to_native(benign[0].intent)
    meta = adapter.get_meta(native)
    assert meta["alg"] == "Ed25519" and meta["schema_version"] == "1.0"
    assert set(meta) >= {"alg", "key_id", "schema_version", "adapter_version"}
    assert CRYPTO_FIELD in str(native) or CRYPTO_FIELD in native


def test_adapters_declare_what_they_cannot_express(adapter):
    assert isinstance(adapter.SPEC["no_equivalent"], list)
    assert adapter.SPEC["no_equivalent"] or adapter.PROTOCOL == "ap2"
