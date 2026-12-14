"""Tamper-evident, hash-chained decision log.

Entry ``n`` stores ``prev`` (the hash of entry ``n-1``, or 64 zeros) and
``hash = sha256(canonical_json({"seq": n, "prev": prev, "record": record}))``. Editing,
deleting, inserting or reordering any entry breaks the chain at that point. A clean cut of the
*tail* leaves a valid shorter chain, so callers anchor the head hash somewhere else (a
receipt, a periodic checkpoint) and pass it as ``expected_head``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from contracts.canonical import canonical_json, sha256_hex

GENESIS = "0" * 64


def entry_hash(seq: int, prev: str, record: dict[str, Any]) -> str:
    return sha256_hex(canonical_json({"seq": seq, "prev": prev, "record": record}))


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    index: int | None = None  # first bad entry
    reason: str = ""


def verify_chain(entries: list[dict[str, Any]], expected_head: str | None = None) -> VerifyResult:
    prev = GENESIS
    for n, e in enumerate(entries):
        if e.get("seq") != n:
            return VerifyResult(False, n, f"sequence gap: expected {n}, found {e.get('seq')}")
        if e.get("prev") != prev:
            return VerifyResult(False, n, "broken link to the previous entry")
        if e.get("hash") != entry_hash(n, prev, e.get("record", {})):
            return VerifyResult(False, n, "entry content does not match its hash")
        prev = e["hash"]
    if expected_head is not None and prev != expected_head:
        return VerifyResult(False, len(entries), "head does not match the anchored head")
    return VerifyResult(True)


class DecisionLog:
    """Append-only; in memory, optionally mirrored to a JSON Lines file."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.entries: list[dict[str, Any]] = []
        self.path = Path(path) if path is not None else None
        self.head = GENESIS

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        seq = len(self.entries)
        e = {"seq": seq, "prev": self.head, "record": record}
        e["hash"] = entry_hash(seq, self.head, record)
        self.entries.append(e)
        self.head = e["hash"]
        if self.path is not None:
            with self.path.open("a") as f:
                f.write(json.dumps(e, sort_keys=True) + "\n")
        return e

    def verify(self, expected_head: str | None = None) -> VerifyResult:
        return verify_chain(self.entries, expected_head)

    @classmethod
    def load(cls, path: str | Path) -> DecisionLog:
        """Read a log file as-is (no verification; call ``verify``)."""
        log = cls()
        log.entries = [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]
        log.head = log.entries[-1]["hash"] if log.entries else GENESIS
        log.path = Path(path)
        return log
