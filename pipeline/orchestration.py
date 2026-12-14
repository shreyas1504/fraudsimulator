"""Dagster assets for the lab pipeline, daily-partitioned:

bronze_events -> lake_tables (dbt silver/gold + asset checks) -> fraud_model -> scores
-> decisions -> queue_sim

Error-severity checks (null rate, amount range, label delay) are blocking: if one fails, the run
stops before the model and everything after it. Warn-severity checks (freshness, row-count anomaly)
are reported and do not block. Each day reads the bronze already present for earlier days (gold
features need up to 30 days of history), so backfill oldest first.

python -m pipeline.orchestration --from 2026-01-01 --to 2026-01-14   # backfill, no UI
dagster dev -m pipeline.definitions                                   # the same assets in the UI
"""

# No `from __future__ import annotations`: Dagster checks the `context` annotation at runtime.
import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

import dagster as dg

from pipeline import daily
from pipeline.lakehouse import DEFAULT_LAKE
from streaming.schemas import MAX_AMOUNT_CENTS

ASSET_KEYS = ("bronze_events", "lake_tables", "fraud_model", "scores", "decisions", "queue_sim")
CHECKS = {  # name -> blocking
    "null_rate": True,
    "amount_range": True,
    "label_delay": True,
    "freshness": False,
    "row_count_anomaly": False,
}


class LabResource(dg.ConfigurableResource):
    lake_root: str = str(DEFAULT_LAKE / "dagster")
    seed: int = 42
    sim_overrides: str = "{}"  # JSON merged into configs/lab/simulator.yaml
    agent_sessions: int = 0  # X1 agent sessions mixed into the stream (0: card events only)
    max_amount_cents: int = MAX_AMOUNT_CENTS
    freshness_as_of_offset_seconds: float = 0.0
    decline_rate: float = 0.002
    review_rate: float = 0.01
    analyst_capacity_per_day: int = 25

    @property
    def lake(self) -> Path:
        return Path(self.lake_root)


def _meta(out: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in out.items() if isinstance(v, int | float | str)}


def build_assets(start_date: str, end_date: str) -> list[Any]:
    """The six assets over daily partitions [start_date, end_date)."""
    parts = dg.DailyPartitionsDefinition(start_date=start_date, end_date=end_date)

    @dg.asset(partitions_def=parts)
    def bronze_events(context: dg.AssetExecutionContext, lab: LabResource) -> dg.MaterializeResult:
        out = daily.ingest_day(
            lab.lake, context.partition_key, lab.seed, lab.sim_overrides, lab.agent_sessions
        )
        return dg.MaterializeResult(metadata=_meta(out))

    @dg.asset(
        partitions_def=parts,
        deps=[bronze_events],
        check_specs=[
            dg.AssetCheckSpec(name, asset="lake_tables", blocking=blocking)
            for name, blocking in CHECKS.items()
        ],
    )
    def lake_tables(context: dg.AssetExecutionContext, lab: LabResource) -> Any:
        day = context.partition_key
        report = daily.build_day(
            lab.lake,
            day,
            {
                "max_amount_cents": lab.max_amount_cents,
                "as_of_offset_seconds": lab.freshness_as_of_offset_seconds,
            },
        )
        if report.dbt_failed:
            raise dg.Failure(f"dbt tests failed: {report.dbt_failed}")
        yield dg.MaterializeResult(
            metadata={
                **_meta(report.summary()),
                "output_hash": daily.day_inputs_hash(lab.lake, day),
            }
        )
        for c in report.checks:
            yield dg.AssetCheckResult(
                check_name=c["name"],
                passed=bool(c["passed"]),
                severity=dg.AssetCheckSeverity.ERROR
                if c["severity"] == "error"
                else dg.AssetCheckSeverity.WARN,
                metadata={
                    "observed": float(c["observed"]),
                    "threshold": float(c["threshold"]),
                    "detail": c["detail"],
                },
            )

    @dg.asset(partitions_def=parts, deps=[lake_tables])
    def fraud_model(context: dg.AssetExecutionContext, lab: LabResource) -> dg.MaterializeResult:
        return dg.MaterializeResult(
            metadata=_meta(daily.train_day(lab.lake, context.partition_key))
        )

    @dg.asset(partitions_def=parts, deps=[fraud_model])
    def scores(context: dg.AssetExecutionContext, lab: LabResource) -> dg.MaterializeResult:
        return dg.MaterializeResult(
            metadata=_meta(daily.score_day(lab.lake, context.partition_key))
        )

    @dg.asset(partitions_def=parts, deps=[scores])
    def decisions(context: dg.AssetExecutionContext, lab: LabResource) -> dg.MaterializeResult:
        out = daily.decide_day(lab.lake, context.partition_key, lab.decline_rate, lab.review_rate)
        return dg.MaterializeResult(metadata=_meta(out))

    @dg.asset(partitions_def=parts, deps=[decisions])
    def queue_sim(context: dg.AssetExecutionContext, lab: LabResource) -> dg.MaterializeResult:
        out = daily.queue_day(lab.lake, context.partition_key, lab.analyst_capacity_per_day)
        return dg.MaterializeResult(metadata=_meta(out))

    return [bronze_events, lake_tables, fraud_model, scores, decisions, queue_sim]


def output_hashes(result: dg.ExecuteInProcessResult) -> dict[str, str]:
    """asset key -> the output_hash recorded in its materialization metadata."""
    out = {}
    for e in result.get_asset_materialization_events():
        m = e.event_specific_data.materialization
        out[m.asset_key.to_user_string()] = m.metadata["output_hash"].value
    return out


def simulator_period(overrides: dict[str, Any] | None = None) -> tuple[str, str]:
    """[start, end) dates of the simulated period, from configs/lab/simulator.yaml."""
    from fraudlab.data.simulator import load_config

    cfg = load_config(overrides=overrides)
    start = dt.datetime.fromtimestamp(float(cfg["start_ts"]), tz=dt.UTC).date()
    return start.isoformat(), (start + dt.timedelta(days=int(cfg["days"]))).isoformat()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Backfill the daily lab pipeline (no Dagster UI).")
    ap.add_argument("--lake", default=str(DEFAULT_LAKE / "dagster"))
    ap.add_argument("--from", dest="start", default=None, help="first day (default: period start)")
    ap.add_argument("--to", dest="end", default=None, help="last day, inclusive")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--sim", default="{}", help="simulator overrides as JSON")
    ap.add_argument("--agents", type=int, default=0, help="X1 agent sessions to mix in")
    args = ap.parse_args(argv)

    start, end = simulator_period(json.loads(args.sim))
    first = args.start or start
    last = args.end or (dt.date.fromisoformat(end) - dt.timedelta(days=1)).isoformat()
    assets = build_assets(start, end)
    lab = LabResource(
        lake_root=args.lake, seed=args.seed, sim_overrides=args.sim, agent_sessions=args.agents
    )
    instance = dg.DagsterInstance.ephemeral()
    report, day = [], dt.date.fromisoformat(first)
    while day <= dt.date.fromisoformat(last):
        r = dg.materialize(
            assets,
            partition_key=day.isoformat(),
            resources={"lab": lab},
            instance=instance,
            raise_on_error=False,
        )
        report.append(
            {"partition": day.isoformat(), "success": r.success, "hashes": output_hashes(r)}
        )
        day += dt.timedelta(days=1)
    print(json.dumps(report, indent=2))
    return 0 if all(p["success"] for p in report) else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
