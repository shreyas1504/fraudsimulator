"""Lakehouse: bronze Parquet (from the streaming sink) -> dbt-duckdb silver and gold -> Parquet.

python -m pipeline.lakehouse --memory              # simulate, stream in memory, build all layers
python -m pipeline.lakehouse --lake data/lake      # build silver/gold over an existing bronze

Layout under the lake root (git-ignored):
  bronze/event_date=YYYY-MM-DD/part-*.parquet      streaming sink output, duplicates included
  quarantine/event_date=YYYY-MM-DD/part-*.parquet  events that broke the ingestion contract
  silver/events/event_date=YYYY-MM-DD/*.parquet    unique events by event-time day
  silver/late_quarantine.parquet                   events beyond the allowed lateness
  gold/{features,labels,model_inputs}.parquet
  warehouse.duckdb, dbt/{target,logs}              dbt's DuckDB file, manifest and docs
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import yaml

from fraudlab.features.definitions import ALLOWED_LATENESS_SECONDS
from streaming.bronze_sink import DLQ_TOPIC, BronzeSink, read_quarantine
from streaming.producer import FaultConfig, ProduceReport, publish
from streaming.schemas import message_key, serialize

ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = ROOT / "dbt"
DEFAULT_LAKE = ROOT / "data" / "lake"
TOPIC = "transactions"
_PROJECT = yaml.safe_load((DBT_DIR / "dbt_project.yml").read_text())["vars"]
CHARGEBACK = {
    "min_days": _PROJECT["chargeback_min_days"],
    "mean_extra_days": _PROJECT["chargeback_mean_extra_days"],
    "max_days": _PROJECT["chargeback_max_days"],
}
if _PROJECT["allowed_lateness_seconds"] != ALLOWED_LATENESS_SECONDS:  # pragma: no cover
    raise RuntimeError("dbt var allowed_lateness_seconds drifted from fraudlab.features")


@dataclass
class LakeReport:
    bronze_rows: int
    silver_rows: int
    duplicates_removed: int
    late_events: int
    too_late_quarantined: int
    gold_rows: int
    dbt_failed: list[str]
    dbt_results: list[dict[str, str]] = field(repr=False)
    contract_quarantined: int = 0
    checks: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        out = asdict(self)
        results = out.pop("dbt_results")
        out["dbt_models"] = sum(r["resource_type"] == "model" for r in results)
        out["dbt_tests"] = sum(r["resource_type"] == "test" for r in results)
        out["checks_failed"] = [c["name"] for c in out.pop("checks") if not c["passed"]]
        return out


def write_bronze(
    events: list[dict[str, Any]],
    root: str | Path,
    seed: int = 42,
    faults: FaultConfig | None = None,
    extra_events: list[dict[str, Any]] | None = None,
    offset_base: int = 0,
) -> ProduceReport:
    """Simulator events -> in-memory topic (with faults) -> bronze Parquet via the streaming sink.

    ``extra_events`` are sent after everything else, as-is (e.g. a planted too-late event).
    ``offset_base`` is the topic's log start offset (daily ingests continue one topic's offsets).
    """
    from streaming.broker import InMemoryBroker

    broker = InMemoryBroker(offset_base=offset_base)
    broker.create_topic(TOPIC, 3)
    broker.create_topic(DLQ_TOPIC, 1)
    producer = broker.producer()
    report = publish(producer, TOPIC, events, seed=seed, faults=faults)
    for e in extra_events or []:
        producer.send(TOPIC, message_key(e), serialize(e))
    producer.flush()
    bronze, quarantine = Path(root) / "bronze", Path(root) / "quarantine"
    for d in (bronze, quarantine):
        if d.exists():
            shutil.rmtree(d)
    BronzeSink(
        broker.consumer("bronze", [TOPIC]), broker.producer(), bronze, quarantine_root=quarantine
    ).run_until_idle()
    return report


def _dbt(args: list[str], root: Path, dbt_vars: dict[str, Any]) -> Any:
    from dbt.cli.main import dbtRunner

    os.environ["FRAUDLAB_LAKE_DB"] = str(root / "warehouse.duckdb")
    os.environ.setdefault("DBT_SEND_ANONYMOUS_USAGE_STATS", "false")
    common = [
        "--project-dir", str(DBT_DIR),
        "--profiles-dir", str(DBT_DIR),
        "--target-path", str(root / "dbt" / "target"),
        "--log-path", str(root / "dbt" / "logs"),
        "--vars", json.dumps(dbt_vars),
    ]  # fmt: skip
    try:
        res = dbtRunner().invoke([*args, *common, "--quiet"])
    finally:  # dbt-duckdb keeps its DuckDB connection open in-process; release the file
        from dbt.adapters.factory import reset_adapters

        reset_adapters()
    if res.exception is not None:
        raise RuntimeError(f"dbt {args[0]} failed: {res.exception}") from res.exception
    return res


def connect(root: str | Path, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(Path(root) / "warehouse.duckdb"), read_only=read_only)


def _export(con: duckdb.DuckDBPyConnection, root: Path) -> None:
    for layer in ("silver", "gold"):
        if (root / layer).exists():
            shutil.rmtree(root / layer)
        (root / layer).mkdir(parents=True)
    con.execute(
        f"COPY (SELECT * FROM silver_events ORDER BY event_ts, event_id) "
        f"TO '{(root / 'silver' / 'events').as_posix()}' (FORMAT parquet, PARTITION_BY (event_date))"
    )
    targets = {
        "silver_late_quarantine": root / "silver" / "late_quarantine.parquet",
        "gold_features": root / "gold" / "features.parquet",
        "gold_labels": root / "gold" / "labels.parquet",
        "gold_model_inputs": root / "gold" / "model_inputs.parquet",
    }
    for table, path in targets.items():
        con.execute(
            f"COPY (SELECT * FROM {table} ORDER BY event_ts, event_id) "
            f"TO '{path.as_posix()}' (FORMAT parquet)"
        )


def build_lake(
    root: str | Path,
    label_as_of_ts: float | None = None,
    docs: bool = False,
    bronze_root: str | Path | None = None,
    quarantine_root: str | Path | None = None,
    max_event_date: str | None = None,
    check_options: dict[str, Any] | None = None,
) -> LakeReport:
    """Run ``dbt build`` (models + tests) over bronze and export silver/gold Parquet under ``root``.

    Bronze and quarantine default to ``root/bronze`` and ``root/quarantine``; a daily run points
    them at the shared lake and limits bronze to ``max_event_date`` (YYYY-MM-DD).
    """
    from pipeline.checks import run_checks

    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    bronze = Path(bronze_root).resolve() if bronze_root else root / "bronze"
    quarantine = Path(quarantine_root).resolve() if quarantine_root else root / "quarantine"
    if not any(bronze.glob("event_date=*/*.parquet")):
        raise FileNotFoundError(f"no bronze Parquet under {bronze}")
    (root / "warehouse.duckdb").unlink(missing_ok=True)
    dbt_vars: dict[str, Any] = {"bronze_glob": f"{bronze.as_posix()}/event_date=*/*.parquet"}
    if max_event_date is not None:
        dbt_vars["max_event_date"] = max_event_date
    if label_as_of_ts is not None:
        dbt_vars["label_as_of_ts"] = float(label_as_of_ts)
    res = _dbt(["build"], root, dbt_vars)
    results = [
        {
            "unique_id": r.node.unique_id,
            "resource_type": str(getattr(r.node.resource_type, "value", r.node.resource_type)),
            "status": str(getattr(r.status, "value", r.status)),
        }
        for r in res.result.results
    ]
    failed = [r["unique_id"] for r in results if r["status"] not in ("success", "pass")]
    if docs:
        _dbt(["docs", "generate"], root, dbt_vars)
    con = connect(root, read_only=False)
    try:
        q = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
        bronze_rows = q("SELECT count(*) FROM stg_bronze_events")
        unique_ids = q("SELECT count(*) FROM silver_events_all")
        report = LakeReport(
            bronze_rows=bronze_rows,
            silver_rows=q("SELECT count(*) FROM silver_events"),
            duplicates_removed=bronze_rows - unique_ids,
            late_events=q("SELECT count(*) FROM silver_events WHERE arrival_class = 'late'"),
            too_late_quarantined=q("SELECT count(*) FROM silver_late_quarantine"),
            gold_rows=q("SELECT count(*) FROM gold_model_inputs"),
            dbt_failed=failed,
            dbt_results=results,
            contract_quarantined=_quarantined(quarantine, max_event_date),
            checks=[c.as_dict() for c in run_checks(con, **(check_options or {}))]
            if not failed
            else [],
        )
        if not failed:
            _export(con, root)
    finally:
        con.close()
    return report


def _quarantined(root: Path, max_event_date: str | None) -> int:
    q = read_quarantine(root)
    if max_event_date is None or q.empty:
        return len(q)
    return int((q["event_date"].astype(str) <= max_event_date).sum())


def _overrides(items: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for item in items:
        key, _, raw = item.partition("=")
        node = out
        *parents, leaf = key.split(".")
        for p in parents:
            node = node.setdefault(p, {})
        node[leaf] = yaml.safe_load(raw)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the bronze/silver/gold lake with dbt-duckdb.")
    ap.add_argument("--lake", default=str(DEFAULT_LAKE))
    ap.add_argument("--memory", action="store_true", help="simulate and stream bronze in memory")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--agents", type=int, default=0, help="X1 agent sessions to mix in (--memory)")
    ap.add_argument("--as-of", type=float, default=None, help="label as-of time (epoch seconds)")
    ap.add_argument("--docs", action="store_true", help="also run dbt docs generate")
    args = ap.parse_args(argv)

    root = Path(args.lake)
    if args.memory:
        from fraudlab.data.simulator import load_config, simulate

        cfg = load_config(overrides=_overrides(args.set))
        events = simulate(cfg, args.seed).events
        if args.agents:
            from pipeline.agents import agent_events

            start = float(cfg["start_ts"])
            agents = agent_events(
                seed=args.seed,
                n_sessions=args.agents,
                start_ts=start,
                end_ts=start + int(cfg["days"]) * 86400,
            )
            events = sorted(
                events + agents,
                key=lambda e: (e["event_ts"], e["event_id"]),
            )
        write_bronze(events, root, seed=args.seed)
    report = build_lake(root, label_as_of_ts=args.as_of, docs=args.docs)
    print(json.dumps(report.summary(), indent=2))
    return 0 if not report.dbt_failed else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
