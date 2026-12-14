"""Bronze sink: raw events to Parquet partitioned by event_date, at least once.

Each poll is one batch: parse, write Parquet (one file per event_date, named from the batch's
offset ranges so a re-delivered identical batch overwrites its own file), send malformed records
to the dead-letter topic, and only then commit the offsets. A crash anywhere before the commit
re-delivers the batch: nothing is lost, and any duplicates are removed in silver by event_id.

Files are written atomically (a temporary file, then a rename), so a process killed mid-write
never leaves a partial Parquet file where readers look; a restarted sink deletes leftover
temporary files. ``fail_hook`` stages (chaos tests): before_write, file_written_not_published,
after_file, before_commit, after_commit.

Parsed events that break the ingestion contract (streaming.schemas.contract_violations) go to the
quarantine table (same layout as bronze plus a ``reasons`` column) instead of bronze; the rest of
the batch is written and the offsets are committed, so one bad batch never stops the run.
"""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from streaming.broker import Offsets, Record
from streaming.schemas import (
    MalformedEvent,
    contract_violations,
    event_frame,
    parse_event,
    serialize,
)

DLQ_TOPIC = "transactions.dlq"
BRONZE_COLUMNS = [
    "event_id",
    "event_ts",
    "card_id",
    "payload",
    "kafka_topic",
    "kafka_partition",
    "kafka_offset",
]


QUARANTINE_COLUMNS = [*BRONZE_COLUMNS, "reasons"]


def event_date(ts: float) -> str:
    try:
        return datetime.fromtimestamp(float(ts), tz=UTC).date().isoformat()
    except (OverflowError, OSError, ValueError):  # only reachable for quarantined rows
        return "invalid"


def next_offsets(records: list[Record]) -> Offsets:
    out: Offsets = {}
    for r in records:
        k = (r.topic, r.partition)
        out[k] = max(out.get(k, 0), r.offset + 1)
    return out


def send_to_dlq(producer: Any, topic: str, bad: list[tuple[Record, str]]) -> None:
    for r, reason in bad:
        producer.send(
            topic,
            r.key,
            r.value,
            {
                "dlq_reason": reason,
                "source_topic": r.topic,
                "source_partition": str(r.partition),
                "source_offset": str(r.offset),
            },
        )
    producer.flush()


class BronzeSink:
    def __init__(
        self,
        consumer: Any,
        producer: Any,
        root: str | Path,
        batch_size: int = 5000,
        dlq_topic: str = DLQ_TOPIC,
        fail_hook: Callable[[str], None] | None = None,
        poll_timeout: float = 1.0,
        quarantine_root: str | Path | None = None,
    ) -> None:
        self.consumer, self.producer = consumer, producer
        self.root = Path(root)
        self.quarantine_root = Path(quarantine_root or self.root.parent / "quarantine")
        for leftover in [
            *self.root.rglob("*.parquet.tmp"),
            *self.quarantine_root.rglob("*.parquet.tmp"),
        ]:
            leftover.unlink()  # from a sink killed mid-write
        self.batch_size, self.dlq_topic = batch_size, dlq_topic
        self.fail_hook, self.poll_timeout = fail_hook, poll_timeout
        self.journal: list[tuple[Any, ...]] = []
        self.stats = {
            "records": 0,
            "written": 0,
            "malformed": 0,
            "quarantined": 0,
            "files": 0,
            "batches": 0,
        }

    def _hook(self, stage: str) -> None:
        if self.fail_hook:
            self.fail_hook(stage)

    def _write(
        self,
        rows: list[dict[str, Any]],
        records: list[Record],
        root: Path | None = None,
        columns: list[str] = BRONZE_COLUMNS,
        kind: str = "write",
    ) -> None:
        root = root or self.root
        ranges = defaultdict(lambda: [None, None])
        for r in records:
            lo_hi = ranges[(r.topic, r.partition)]
            lo_hi[0] = r.offset if lo_hi[0] is None else min(lo_hi[0], r.offset)
            lo_hi[1] = r.offset if lo_hi[1] is None else max(lo_hi[1], r.offset)
        sig = hashlib.sha1(repr(sorted((k, tuple(v)) for k, v in ranges.items())).encode())
        by_date: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            by_date[event_date(row["event_ts"])].append(row)
        for day in sorted(by_date):
            d = root / f"event_date={day}"
            d.mkdir(parents=True, exist_ok=True)
            path = d / f"part-{sig.hexdigest()[:16]}.parquet"
            tmp = path.with_name(path.name + ".tmp")
            table = pa.Table.from_pylist(by_date[day]).select(columns)
            pq.write_table(table, tmp)
            self._hook("file_written_not_published")
            os.replace(tmp, path)  # atomic on POSIX: readers see the old file or the whole new one
            self.journal.append((kind, str(path.relative_to(root)), len(by_date[day])))
            self.stats["files"] += 1
            self._hook("after_file")

    def run_once(self) -> int:
        records = self.consumer.poll_batch(self.batch_size, self.poll_timeout)
        if not records:
            return 0
        parsed, bad = [], []
        for r in records:
            try:
                parsed.append((r, parse_event(r.value)))
            except MalformedEvent as m:
                bad.append((r, m.reason))
        violations = contract_violations(event_frame([e for _, e in parsed]))
        rows, quarantined = [], []
        for i, (r, e) in enumerate(parsed):
            row = {
                "event_id": e["event_id"],
                "event_ts": float(e["event_ts"]),
                "card_id": e.get("card_id"),
                "payload": serialize(e).decode(),
                "kafka_topic": r.topic,
                "kafka_partition": r.partition,
                "kafka_offset": r.offset,
            }
            if i in violations:
                quarantined.append({**row, "reasons": ";".join(violations[i])})
            else:
                rows.append(row)
        self._hook("before_write")
        if rows:
            self._write(rows, records)
        if quarantined:
            self._write(
                quarantined, records, self.quarantine_root, QUARANTINE_COLUMNS, "quarantine"
            )
        if bad:
            send_to_dlq(self.producer, self.dlq_topic, bad)
            self.journal.append(("dlq", len(bad)))
        self._hook("before_commit")
        offsets = next_offsets(records)
        self.consumer.commit(offsets)
        self._hook("after_commit")
        self.journal.append(("commit", {f"{t}:{p}": o for (t, p), o in sorted(offsets.items())}))
        self.stats["records"] += len(records)
        self.stats["written"] += len(rows)
        self.stats["malformed"] += len(bad)
        self.stats["quarantined"] += len(quarantined)
        self.stats["batches"] += 1
        return len(records)

    def run_until_idle(self, max_empty_polls: int = 1) -> dict[str, int]:
        empty = 0
        while empty < max_empty_polls:
            empty = empty + 1 if self.run_once() == 0 else 0
        return self.stats


def read_bronze(root: str | Path) -> pd.DataFrame:
    """All bronze rows (event_date from the Hive-style directory)."""
    import duckdb

    root = Path(root)
    if not any(root.glob("event_date=*/*.parquet")):
        return pd.DataFrame(columns=[*BRONZE_COLUMNS, "event_date"])
    return duckdb.sql(
        f"SELECT * FROM read_parquet('{root.as_posix()}/event_date=*/*.parquet', "
        "hive_partitioning = true)"
    ).df()


def read_quarantine(root: str | Path) -> pd.DataFrame:
    """All quarantined rows (empty frame with the quarantine columns when there are none)."""
    import duckdb

    root = Path(root)
    if not any(root.glob("event_date=*/*.parquet")):
        return pd.DataFrame(columns=[*QUARANTINE_COLUMNS, "event_date"])
    return duckdb.sql(
        f"SELECT * FROM read_parquet('{root.as_posix()}/event_date=*/*.parquet', "
        "hive_partitioning = true, hive_types_autocast = false)"
    ).df()
