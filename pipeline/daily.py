"""One day of the lab pipeline as plain functions; pipeline/orchestration.py wraps them as Dagster
assets. Every function rewrites its own day's outputs in full, so reruns are idempotent, and every
output gets a content hash (not a file-bytes hash) so reruns can be compared.

Layout under the lake root:
  bronze/event_date=D/, quarantine/event_date=D/     ingest (streaming sink, contract quarantine)
  runs/D/                                            dbt warehouse + silver/gold as of day D
  ml/D/model.json, scores.parquet, decisions.parquet, queue.json
"""

from __future__ import annotations

import datetime as dt
import functools
import hashlib
import json
import math
import shutil
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd

from contracts.policy import Action
from streaming.bronze_sink import event_date

DAY_SECONDS = 86400
OFFSETS_PER_DAY = 10**7  # per partition; the default simulator sends ~17k per partition per day
MODEL_FEATURES = (
    "card_tx_count_1h",
    "card_tx_count_24h",
    "card_distinct_devices_24h",
    "amount_vs_card_median_30d",
    "log_amount",
    "is_ecom",
)


def day_end_ts(day: str) -> float:
    """Epoch seconds at the end of ``day`` (the next midnight, UTC)."""
    d = dt.date.fromisoformat(day) + dt.timedelta(days=1)
    return dt.datetime(d.year, d.month, d.day, tzinfo=dt.UTC).timestamp()


def day_seed(seed: int, day: str) -> int:
    """A per-day seed that does not depend on which other days were run, or in what order."""
    return int.from_bytes(hashlib.sha256(f"{seed}:{day}".encode()).digest()[:4], "big")


def frame_hash(df: pd.DataFrame, sort_by: list[str]) -> str:
    ordered = df.sort_values(sort_by, kind="mergesort").reset_index(drop=True)
    return hashlib.sha256(ordered.to_csv(index=False, float_format="%.12g").encode()).hexdigest()


def json_hash(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


@functools.lru_cache(maxsize=4)
def simulated_events(seed: int, overrides_json: str) -> tuple[dict[str, Any], ...]:
    from fraudlab.data.simulator import load_config, simulate

    return tuple(simulate(load_config(overrides=json.loads(overrides_json)), seed).events)


@functools.lru_cache(maxsize=4)
def simulated_agent_events(
    seed: int, n_sessions: int, overrides_json: str = "{}"
) -> tuple[dict[str, Any], ...]:
    """X1 agent sessions (source=agent) spread over the card simulator's period, generated once per
    (seed, n, period) and shared by all days."""
    from fraudlab.data.simulator import load_config
    from pipeline.agents import agent_events

    if not n_sessions:
        return ()
    cfg = load_config(overrides=json.loads(overrides_json))
    start = float(cfg["start_ts"])
    end = start + int(cfg["days"]) * DAY_SECONDS
    return tuple(agent_events(seed=seed, n_sessions=n_sessions, start_ts=start, end_ts=end))


def _replace_dir(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.exists():
        shutil.move(str(src), str(dst))
    else:
        dst.mkdir()


def day_offset_base(day: str) -> int:
    """Kafka offsets for ``day`` start here, so they grow across days in date order (whatever order
    the days are ingested in) like one continuous topic. Silver's watermark and dedup order by
    offset within a partition, so restarting at 0 each day would make every earlier day look late."""
    return dt.date.fromisoformat(day).toordinal() * OFFSETS_PER_DAY


def ingest_day(
    lake: Path, day: str, seed: int, overrides_json: str = "{}", agent_sessions: int = 0
) -> dict[str, Any]:
    """Stream ``day``'s simulated card events and agent sessions (with faults) through the bronze
    sink into the lake: one topic, one schema, one pipeline."""
    from pipeline.lakehouse import write_bronze

    mixed = [
        *simulated_events(seed, overrides_json),
        *simulated_agent_events(seed, agent_sessions, overrides_json),
    ]
    events = sorted(
        (e for e in mixed if event_date(e["event_ts"]) == day),
        key=lambda e: (e["event_ts"], e["event_id"]),
    )
    staging = lake / "_staging" / day
    if staging.exists():
        shutil.rmtree(staging)
    produced = write_bronze(
        events, staging, seed=day_seed(seed, day), offset_base=day_offset_base(day)
    )
    if produced.messages >= OFFSETS_PER_DAY:  # pragma: no cover - 500x the default volume
        raise ValueError(f"{produced.messages} messages on {day} overflow the daily offset range")
    part = f"event_date={day}"
    _replace_dir(staging / "bronze" / part, lake / "bronze" / part)
    _replace_dir(staging / "quarantine" / part, lake / "quarantine" / part)
    shutil.rmtree(staging)
    files = sorted((lake / "bronze" / part).glob("*.parquet"))
    if files:
        rows = duckdb.sql(
            f"SELECT event_id, event_ts, kafka_partition, kafka_offset FROM read_parquet("
            f"{[f.as_posix() for f in files]})"
        ).df()
    else:
        rows = pd.DataFrame(columns=["event_id", "event_ts", "kafka_partition", "kafka_offset"])
    return {
        "events": len(events),
        "agent_events": sum(e["source"] == "agent" for e in events),
        "bronze_rows": len(rows),
        "duplicates": produced.duplicates,
        "output_hash": frame_hash(rows, ["kafka_partition", "kafka_offset", "event_id"]),
    }


def build_day(lake: Path, day: str, check_options: dict[str, Any] | None = None) -> Any:
    """dbt silver/gold over all bronze up to ``day``, labels as of the end of ``day``."""
    from pipeline.lakehouse import build_lake

    return build_lake(
        lake / "runs" / day,
        label_as_of_ts=day_end_ts(day),
        bronze_root=lake / "bronze",
        quarantine_root=lake / "quarantine",
        max_event_date=day,
        check_options=check_options,
    )


def day_inputs_hash(lake: Path, day: str) -> str:
    df = pd.read_parquet(lake / "runs" / day / "gold" / "model_inputs.parquet")
    df = df[df["event_date"].astype(str) == day]
    return frame_hash(df, ["event_id"])


def _design(df: pd.DataFrame) -> np.ndarray:
    x = pd.DataFrame(
        {
            "card_tx_count_1h": df["card_tx_count_1h"].astype(float),
            "card_tx_count_24h": df["card_tx_count_24h"].astype(float),
            "card_distinct_devices_24h": df["card_distinct_devices_24h"].astype(float),
            "amount_vs_card_median_30d": df["amount_vs_card_median_30d"].astype(float).fillna(1.0),
            "log_amount": np.log1p(df["amount_cents"].astype(float)),
            "is_ecom": (df["channel"] == "ecom").astype(float),
        }
    )
    return x[list(MODEL_FEATURES)].to_numpy()


def train_day(lake: Path, day: str) -> dict[str, Any]:
    """Logistic regression on what is known at the end of ``day``: a payment counts as fraud only if
    its chargeback has arrived by then (the rest are presumed legitimate, as in production). With
    fewer than two known frauds (the first days, given the 2-day minimum delay) the model is the
    smoothed base rate."""
    from sklearn.linear_model import LogisticRegression

    as_of = day_end_ts(day)
    df = pd.read_parquet(lake / "runs" / day / "gold" / "model_inputs.parquet")
    df = df[df["event_ts"] < as_of].sort_values("event_id", kind="mergesort")
    y = (df["is_fraud"] & (df["label_available_ts"] <= as_of)).to_numpy()
    n, pos = len(y), int(y.sum())
    model: dict[str, Any] = {
        "partition": day,
        "as_of_ts": as_of,
        "n_train": n,
        "n_known_fraud": pos,
    }
    if pos < 2 or n - pos < 2:
        model.update(kind="base_rate", score=(pos + 1) / (n + 2))
    else:
        x = _design(df)
        mean, scale = x.mean(axis=0), x.std(axis=0)
        scale[scale == 0] = 1.0
        lr = LogisticRegression(class_weight="balanced", max_iter=2000)
        lr.fit((x - mean) / scale, y)
        model.update(
            kind="logistic",
            features=list(MODEL_FEATURES),
            mean=[round(float(v), 12) for v in mean],
            scale=[round(float(v), 12) for v in scale],
            coef=[round(float(v), 10) for v in lr.coef_[0]],
            intercept=round(float(lr.intercept_[0]), 10),
        )
    out = lake / "ml" / day
    out.mkdir(parents=True, exist_ok=True)
    (out / "model.json").write_text(json.dumps(model, indent=2, sort_keys=True) + "\n")
    return {**model, "output_hash": json_hash(model)}


def score_day(lake: Path, day: str) -> dict[str, Any]:
    model = json.loads((lake / "ml" / day / "model.json").read_text())
    df = pd.read_parquet(lake / "runs" / day / "gold" / "model_inputs.parquet")
    df = df[df["event_date"].astype(str) == day].sort_values("event_id", kind="mergesort")
    if model["kind"] == "base_rate":
        score = np.full(len(df), model["score"])
    else:
        z = (_design(df) - np.array(model["mean"])) / np.array(model["scale"])
        score = 1 / (1 + np.exp(-(z @ np.array(model["coef"]) + model["intercept"])))
    scores = pd.DataFrame(
        {
            "event_id": df["event_id"].to_numpy(),
            "event_ts": df["event_ts"].to_numpy(),
            "event_date": day,
            "source": df["source"].to_numpy(),
            "amount_cents": df["amount_cents"].to_numpy(),
            "score": np.round(score, 12),
            "is_fraud": df["is_fraud"].to_numpy(),  # ground truth, for the queue simulation only
        }
    )
    scores.to_parquet(lake / "ml" / day / "scores.parquet", index=False)
    return {"rows": len(scores), "output_hash": frame_hash(scores, ["event_id"])}


def decide_day(lake: Path, day: str, decline_rate: float, review_rate: float) -> dict[str, Any]:
    """Rank-based placeholder policy (M4 replaces it with calibrated costs): the top
    ``decline_rate`` of the day's payments by score are declined, the next ``review_rate`` go to
    step-up review, the rest are approved. Ties break on event_id."""
    s = pd.read_parquet(lake / "ml" / day / "scores.parquet")
    s = s.sort_values(["score", "event_id"], ascending=[False, True], kind="mergesort")
    n = len(s)
    n_decline = math.floor(decline_rate * n)
    n_review = math.floor(review_rate * n)
    action = np.full(n, Action.APPROVE.value, dtype=object)
    action[:n_decline] = Action.DECLINE.value
    action[n_decline : n_decline + n_review] = Action.STEP_UP.value
    s = s.assign(action=action, rank=np.arange(1, n + 1))
    s.to_parquet(lake / "ml" / day / "decisions.parquet", index=False)
    counts = {a.value: int((s["action"] == a.value).sum()) for a in Action}
    return {**counts, "output_hash": frame_hash(s, ["event_id"])}


def queue_day(lake: Path, day: str, capacity: int) -> dict[str, Any]:
    """Analyst queue for the day: step-up cases are reviewed highest score first, up to
    ``capacity``; the rest are approved unreviewed at the end of the day (no carry-over here;
    m5-queue models the backlog)."""
    d = pd.read_parquet(lake / "ml" / day / "decisions.parquet")
    queue = d[d["action"] == Action.STEP_UP.value].sort_values("rank", kind="mergesort")
    reviewed, unreviewed = queue.iloc[:capacity], queue.iloc[capacity:]
    approved = d[d["action"] == Action.APPROVE.value]
    declined = d[d["action"] == Action.DECLINE.value]
    out = {
        "partition": day,
        "payments": len(d),
        "fraud": int(d["is_fraud"].sum()),
        "declined": len(declined),
        "fraud_declined": int(declined["is_fraud"].sum()),
        "queued": len(queue),
        "reviewed": len(reviewed),
        "fraud_caught_in_review": int(reviewed["is_fraud"].sum()),
        "unreviewed_released": len(unreviewed),
        "fraud_missed": int(approved["is_fraud"].sum()) + int(unreviewed["is_fraud"].sum()),
        "capacity": capacity,
    }
    (lake / "ml" / day / "queue.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    return {**out, "output_hash": json_hash(out)}
