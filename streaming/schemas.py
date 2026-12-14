"""Event checks at the edge of the pipeline, in two layers.

1. ``parse_event``: JSON, then the payment_attempt JSON Schema (contracts/). A record that fails is
   not an event at all; the bronze sink sends it to the dead-letter topic.
2. ``contract_violations``: a Pandera contract over a batch of parsed events for the business rules
   the JSON Schema cannot express (plausible amounts and times, known currencies and channels, MCC
   and country formats, coordinates, IP addresses, a card id on card events). A row that fails is a
   well-formed but untrustworthy event; the bronze sink writes it to the quarantine table with the
   names of the rules it broke, and the rest of the batch goes on to bronze.
"""

from __future__ import annotations

import ipaddress
import json
from typing import Any

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

from contracts.validate import validate

MIN_EVENT_TS = 946_684_800.0  # 2000-01-01T00:00:00Z
MAX_EVENT_TS = 4_102_444_800.0  # 2100-01-01T00:00:00Z
MAX_AMOUNT_CENTS = 5_000_000  # $50,000: above any simulated payment (max ~$8.3k), well below abuse
CURRENCIES = frozenset({"USD", "EUR", "GBP", "CAD", "INR"})
CHANNELS = frozenset({"pos", "ecom", "refund", "agent"})
FRAME_COLUMNS = [
    "event_id",
    "event_ts",
    "source",
    "card_id",
    "merchant_category",
    "amount_cents",
    "currency",
    "channel",
    "ip",
    "action",
    "country",
    "lat",
    "lon",
]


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


def message_key(event: dict[str, Any]) -> bytes:
    """Kafka key: the card for card events, the agent session for agent events (a session's steps
    stay in one partition, in order), else the customer."""
    if event.get("card_id"):
        return str(event["card_id"]).encode()
    ctx = event.get("agent_context") or {}
    return str(ctx.get("session_id") or event.get("customer_id") or "").encode()


def serialize(event: dict[str, Any]) -> bytes:
    return json.dumps(event, sort_keys=True, separators=(",", ":")).encode()


def event_frame(events: list[dict[str, Any]]) -> pd.DataFrame:
    """Parsed events -> the flat frame the ingestion contract checks (index = position in batch)."""
    rows = []
    for e in events:
        geo = e.get("geo") or {}
        rows.append(
            {
                **{c: e.get(c) for c in FRAME_COLUMNS[:9]},
                "action": (e.get("agent_context") or {}).get("action"),
                "country": geo.get("country"),
                "lat": geo.get("lat"),
                "lon": geo.get("lon"),
            }
        )
    return pd.DataFrame(rows, columns=FRAME_COLUMNS)


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def _nonempty(s: pd.Series) -> pd.Series:
    return s.map(lambda v: isinstance(v, str) and v != "")


def _is_ip(v: Any) -> bool:
    try:
        ipaddress.ip_address(v)
    except (TypeError, ValueError):
        return False
    return True


def _in_range_or_missing(s: pd.Series, lo: float, hi: float) -> pd.Series:
    n = _num(s)
    return s.isna() | ((n >= lo) & (n <= hi))


def _matches(s: pd.Series, pattern: str) -> pd.Series:
    return s.astype("string").str.fullmatch(pattern).fillna(False).astype(bool)


_RULES: dict[str, Any] = {
    "event_id_present": lambda df: _nonempty(df["event_id"]),
    "event_ts_plausible": lambda df: _num(df["event_ts"]).between(MIN_EVENT_TS, MAX_EVENT_TS),
    # an agent browsing a merchant is an event with no money in it; every other event has some
    "amount_positive": lambda df: (
        (_num(df["amount_cents"]) > 0) | ((df["source"] == "agent") & (df["action"] == "browse"))
    ),
    "amount_plausible": lambda df: ~(_num(df["amount_cents"]) > MAX_AMOUNT_CENTS),
    "card_id_for_card_events": lambda df: (df["source"] != "card") | _nonempty(df["card_id"]),
    "currency_supported": lambda df: df["currency"].isin(CURRENCIES),
    "channel_known": lambda df: df["channel"].isin(CHANNELS),
    # card events carry a 4-digit MCC; agent merchants carry a category name (X1 world)
    "mcc_format": lambda df: (df["source"] != "card") | _matches(df["merchant_category"], r"\d{4}"),
    "country_iso2": lambda df: _matches(df["country"], r"[A-Z]{2}"),
    "lat_range": lambda df: _in_range_or_missing(df["lat"], -90, 90),
    "lon_range": lambda df: _in_range_or_missing(df["lon"], -180, 180),
    "ip_format": lambda df: df["ip"].map(_is_ip),
}
CONTRACT_RULES = tuple(_RULES)
INGEST_CONTRACT = pa.DataFrameSchema(
    columns={c: pa.Column(nullable=True, required=True) for c in FRAME_COLUMNS},
    checks=[pa.Check(fn, name=name, ignore_na=False) for name, fn in _RULES.items()],
    strict=True,
    name="payment_attempt_ingest",
)


def contract_violations(frame: pd.DataFrame) -> dict[int, list[str]]:
    """Row position -> names of the contract rules it breaks (empty dict: the batch is clean)."""
    if frame.empty:
        return {}
    try:
        INGEST_CONTRACT.validate(frame.reset_index(drop=True), lazy=True)
    except SchemaErrors as err:
        fc = err.failure_cases
        is_rule = fc["index"].notna() & fc["check"].isin(CONTRACT_RULES)
        if not is_rule.all():  # a structural problem (missing or extra column), not a bad row
            raise ValueError(f"frame does not match the ingest contract: {fc[~is_rule]}") from err
        fc = fc[is_rule]
        out: dict[int, list[str]] = {}
        for idx, check in zip(fc["index"].astype(int), fc["check"], strict=True):
            out.setdefault(int(idx), [])
            if check not in out[int(idx)]:
                out[int(idx)].append(check)
        return {k: sorted(v) for k, v in sorted(out.items())}
    return {}
