"""Bronze sink: raw events to Parquet partitioned by event_date, at least once.

Each poll is one batch: parse, write Parquet (one file per event_date, named from the batch's
offset ranges so a re-delivered identical batch overwrites its own file), send malformed records
to the dead-letter topic, and only then commit the offsets. A crash anywhere before the commit
re-delivers the batch: nothing is lost, and any duplicates are removed in silver by event_id.
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from streaming.broker import Offsets, Record
from streaming.schemas import MalformedEvent, parse_event, serialize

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


def event_date(ts: float) -> str:
    return datetime.fromtimestamp(float(ts), tz=UTC).date().isoformat()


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
    ) -> None:
        self.consumer, self.producer = consumer, producer
        self.root = Path(root)
        self.batch_size, self.dlq_topic = batch_size, dlq_topic
        self.fail_hook, self.poll_timeout = fail_hook, poll_timeout
        self.journal: list[tuple[Any, ...]] = []
        self.stats = {"records": 0, "written": 0, "malformed": 0, "files": 0, "batches": 0}

    def _hook(self, stage: str) -> None:
        if self.fail_hook:
            self.fail_hook(stage)

    def _write(self, rows: list[dict[str, Any]], records: list[Record]) -> None:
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
            d = self.root / f"event_date={day}"
            d.mkdir(parents=True, exist_ok=True)
            path = d / f"part-{sig.hexdigest()[:16]}.parquet"
            table = pa.Table.from_pylist(by_date[day]).select(BRONZE_COLUMNS)
            pq.write_table(table, path)
            self.journal.append(("write", str(path.relative_to(self.root)), len(by_date[day])))
            self.stats["files"] += 1

    def run_once(self) -> int:
        records = self.consumer.poll_batch(self.batch_size, self.poll_timeout)
        if not records:
            return 0
        rows, bad = [], []
        for r in records:
            try:
                e = parse_event(r.value)
            except MalformedEvent as m:
                bad.append((r, m.reason))
                continue
            rows.append(
                {
                    "event_id": e["event_id"],
                    "event_ts": float(e["event_ts"]),
                    "card_id": e.get("card_id"),
                    "payload": serialize(e).decode(),
                    "kafka_topic": r.topic,
                    "kafka_partition": r.partition,
                    "kafka_offset": r.offset,
                }
            )
        self._hook("before_write")
        if rows:
            self._write(rows, records)
        if bad:
            send_to_dlq(self.producer, self.dlq_topic, bad)
            self.journal.append(("dlq", len(bad)))
        self._hook("before_commit")
        offsets = next_offsets(records)
        self.consumer.commit(offsets)
        self.journal.append(("commit", {f"{t}:{p}": o for (t, p), o in sorted(offsets.items())}))
        self.stats["records"] += len(records)
        self.stats["written"] += len(rows)
        self.stats["malformed"] += len(bad)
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
