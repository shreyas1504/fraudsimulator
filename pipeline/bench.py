"""m2b-metrics: throughput, latency and correctness of the streaming pipeline.

Docker backend (the pre-registered run): fresh apache/kafka and redis:7.2 containers; a producer
paced at ``offered_rate`` sends the fixed stream (with injected duplicates, late and malformed
records) while the bronze sink and the online feature consumer run in their own threads. Throughput
is the feature consumer's records/s over the window after the warm-up; latency is from a record's
produce time (a Kafka header) to its features written in Redis, for card events produced after the
warm-up (agent events have no online card features). Then the topic is replayed into a fresh bronze
(the backfill) and gold is built from both; the content hashes must match.

Memory backend (tests): in-memory broker and fakeredis, sequential (produce all, then consume);
same metrics code, timings not comparable.
"""

from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import os
import platform
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from contracts.results import build_envelope
from fraudlab.features.online_redis import OnlineFeatureStore
from pipeline.daily import frame_hash
from streaming.broker import KAFKA_IMAGE, REDIS_IMAGE
from streaming.bronze_sink import BronzeSink
from streaming.feature_consumer import FeatureConsumer
from streaming.producer import FaultConfig, plan_messages

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "lab" / "m2b_pipeline.yaml"
PREREG = "docs/preregistration/m2b-metrics.md"
TOPIC, DLQ = "bench.transactions", "bench.dlq"
TIMING_METRICS = (
    "throughput_events_per_second",
    "bronze_throughput_events_per_second",
    "producer_only_throughput_events_per_second",
    "latency_p50_ms",
    "latency_p99_ms",
    "latency_window_samples",
    "baseline_inprocess_latency_p50_ms",
    "baseline_inprocess_latency_p99_ms",
    "latency_thresholds_met",
    "throughput_thresholds_met",
    "throughput_latency_misses",
)
METRIC_KEYS = (
    "events",
    "messages",
    "card_events",
    "agent_events",
    "offered_rate",
    *TIMING_METRICS,
    "duplicates_injected",
    "duplicates_removed",
    "duplicates_removed_online",
    "late_injected",
    "late_events_recovered",
    "late_events_recovered_online",
    "malformed_injected",
    "malformed_quarantined",
    "valid_records_quarantined",
    "backfill_hash_match",
    "preregistered_correctness_met",
    "correctness_misses",
    "environment",
)
LIMITATIONS = [
    "Single node on a laptop shared with other jobs and containers; not a capacity claim.",
    "Latency covers the local broker and store only, card events only (agent events have no "
    "online card features); timing metrics are volatile and excluded from the determinism hash.",
    "The producer is paced at the offered rate, so throughput above that rate is not measured; "
    "producer_only_throughput is the producer's own ceiling.",
    "Simulated data only (lab card simulator and X1 agent simulator).",
]


def _merge(base: dict[str, Any], extra: dict[str, Any], path: str = "") -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in extra.items():
        if k not in out:
            raise KeyError(f"unknown config key {path}{k}")
        if isinstance(v, dict) and isinstance(out[k], dict) and out[k]:
            out[k] = _merge(out[k], v, f"{path}{k}.")
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(
    path: str | Path | None = None, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    return _merge(yaml.safe_load(Path(path or CONFIG_PATH).read_text()), overrides or {})


def build_stream(cfg: dict[str, Any], seed: int) -> list[dict[str, Any]]:
    """Card events + agent sessions over the card period, the first ``n_events`` by time."""
    from fraudlab.data.simulator import load_config as sim_config
    from fraudlab.data.simulator import simulate
    from pipeline.agents import agent_events

    sc = sim_config(overrides=cfg["simulator"])
    start = float(sc["start_ts"])
    end = start + int(sc["days"]) * 86400
    mixed = simulate(sc, seed).events + agent_events(
        seed=seed, n_sessions=int(cfg["agent_sessions"]), start_ts=start, end_ts=end
    )
    mixed.sort(key=lambda e: (e["event_ts"], e["event_id"]))
    if len(mixed) < cfg["n_events"]:
        raise ValueError(f"stream has {len(mixed)} events, fewer than n_events={cfg['n_events']}")
    return mixed[: int(cfg["n_events"])]


def late_event_ids(msgs: list[tuple[bytes | None, bytes, str]]) -> list[str]:
    """Events delivered behind the running maximum event time (in send order)."""
    newest, late = float("-inf"), []
    for _, value, kind in msgs:
        if kind != "event":
            continue
        e = json.loads(value)
        if e["event_ts"] < newest:
            late.append(e["event_id"])
        newest = max(newest, e["event_ts"])
    return late


def _ratio(num: int, den: int) -> float:
    return 1.0 if den == 0 else round(num / den, 6)


def _pct(values: list[float], q: float) -> float:
    return round(float(np.percentile(values, q)), 3) if values else float("nan")


def _gold_hash(lake: Path) -> str:
    parts = []
    for name in ("features", "labels", "model_inputs"):
        df = pd.read_parquet(lake / "gold" / f"{name}.parquet")
        parts.append(frame_hash(df, ["event_id"]))
    return hashlib.sha256("".join(parts).encode()).hexdigest()


class _Timeline:
    """(wall time, records) per consumer batch."""

    def __init__(self) -> None:
        self.points: list[tuple[float, int]] = []
        self.total = 0

    def add(self, n: int) -> None:
        if n:
            self.points.append((time.time(), n))
            self.total += n

    def rate(self, lo: float | None = None, hi: float | None = None) -> float:
        pts = [(t, n) for t, n in self.points if (lo is None or t >= lo) and (hi is None or t < hi)]
        if lo is not None and hi is not None:
            return sum(n for _, n in pts) / (hi - lo)
        if len(pts) < 2:
            return float("nan")
        return sum(n for _, n in pts[1:]) / (pts[-1][0] - pts[0][0])


def _drain(consumer: Any, total: int, timeline: _Timeline, deadline: float) -> None:
    while timeline.total < total:
        if time.time() > deadline:
            raise TimeoutError(f"consumed {timeline.total} of {total} records before the deadline")
        timeline.add(consumer.run_once())


@contextlib.contextmanager
def docker_services() -> Iterator[tuple[str, Any]]:  # pragma: no cover - needs Docker
    """Fresh Kafka (KRaft) and Redis containers on free ports, same images as docker-compose."""
    import socket
    import uuid

    from redis import Redis
    from testcontainers.core.container import DockerContainer

    from streaming.broker import KafkaBroker, kafka_kraft_env

    def free_port() -> int:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    kport, rport = free_port(), free_port()
    kafka = DockerContainer(KAFKA_IMAGE).with_bind_ports(9092, kport)
    for k, v in kafka_kraft_env(f"localhost:{kport}").items():
        kafka = kafka.with_env(k, v)
    redis_c = DockerContainer(REDIS_IMAGE).with_bind_ports(6379, rport)
    with kafka, redis_c:
        bootstrap = f"localhost:{kport}"
        deadline = time.time() + 120
        while True:
            try:
                KafkaBroker(bootstrap).create_topic(f"probe-{uuid.uuid4().hex[:6]}", 1)
                client = Redis(host="localhost", port=rport)
                client.ping()
                break
            except Exception:
                if time.time() > deadline:
                    raise
                time.sleep(1)
        yield bootstrap, client


def _environment(backend: str) -> dict[str, Any]:
    docker = None
    if backend == "docker":  # pragma: no cover - needs Docker
        import subprocess

        docker = subprocess.run(
            ["docker", "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            check=False,
        ).stdout.strip()
    return {
        "backend": backend,
        "machine": platform.machine(),
        "system": f"{platform.system()} {platform.release()}",
        "cpu_count": os.cpu_count(),
        "kafka_image": KAFKA_IMAGE,
        "redis_image": REDIS_IMAGE,
        "docker_server": docker,
    }


def _send_all(producer: Any, msgs: list, rate: float | None, sent_at: dict[int, float]) -> float:
    """Send every planned message (paced at ``rate`` msgs/s if given); returns the start time."""
    t0 = time.time()
    for i, (key, value, _) in enumerate(msgs):
        if rate:
            ahead = t0 + i / rate - time.time()
            if ahead > 0:
                time.sleep(ahead)
        now = time.time()
        sent_at[i] = now
        producer.send(TOPIC, key, value, headers={"produced_at": repr(now)})
    producer.flush()
    return t0


def run_bench(
    cfg: dict[str, Any], seed: int = 42, backend: str = "docker", workdir: str | Path = "data/bench"
) -> dict[str, Any]:
    from pipeline.lakehouse import build_lake, connect

    t_start = time.time()
    workdir = Path(workdir)
    events = build_stream(cfg, seed)
    faults = FaultConfig(
        duplicate_rate=cfg["faults"]["duplicate_rate"],
        late_rate=cfg["faults"]["late_rate"],
        malformed_rate=cfg["faults"]["malformed_rate"],
    )
    msgs, report = plan_messages(events, seed=seed, faults=faults)
    late_ids = late_event_ids(msgs)
    by_id = {e["event_id"]: e for e in events}
    card_dups = sum(
        1 for _, v, kind in msgs if kind == "duplicate" and json.loads(v).get("source") == "card"
    )
    deadline_s = float(cfg["drain_timeout_seconds"])

    with contextlib.ExitStack() as stack:
        if backend == "docker":  # pragma: no cover - needs Docker
            from streaming.broker import KafkaBroker

            bootstrap, client = stack.enter_context(docker_services())
            broker: Any = KafkaBroker(bootstrap)
        elif backend == "memory":
            import fakeredis

            from streaming.broker import InMemoryBroker

            broker, client = InMemoryBroker(), fakeredis.FakeRedis()
        else:
            raise ValueError(f"unknown backend {backend!r}")
        broker.create_topic(TOPIC, int(cfg["partitions"]))
        broker.create_topic(DLQ, 1)

        # baseline 1: the producer alone (separate topic, unpaced)
        broker.create_topic("bench.producer_only", int(cfg["partitions"]))
        p_only, t = broker.producer(), time.time()
        for key, value, _ in msgs:
            p_only.send("bench.producer_only", key, value)
        p_only.flush()
        producer_eps = len(msgs) / (time.time() - t)

        # the live run
        lake_live = workdir / "live"
        store = OnlineFeatureStore(client, namespace="bench")
        fc = FeatureConsumer(
            broker.consumer("features", [TOPIC]),
            broker.producer(),
            store,
            batch_size=int(cfg["feature_batch"]),
            dlq_topic=DLQ,
            poll_timeout=float(cfg["poll_timeout"]),
        )
        latency_ms: dict[str, float] = {}
        produced_at: dict[str, float] = {}

        def on_processed(record: Any, event: dict[str, Any], features: Any) -> None:
            if features is not None:
                now = time.time()
                sent = float(record.headers["produced_at"])
                produced_at[event["event_id"]] = sent
                latency_ms[event["event_id"]] = (now - sent) * 1000

        fc.on_processed = on_processed
        sink = BronzeSink(
            broker.consumer("bronze", [TOPIC]),
            broker.producer(),
            lake_live / "bronze",
            batch_size=int(cfg["bronze_batch"]),
            dlq_topic=DLQ,
            poll_timeout=float(cfg["poll_timeout"]),
            quarantine_root=lake_live / "quarantine",
        )
        f_line, b_line, sent_at = _Timeline(), _Timeline(), {}
        if backend == "docker":  # pragma: no cover - needs Docker
            deadline = time.time() + deadline_s
            errors: list[BaseException] = []

            def worker(consumer: Any, line: _Timeline) -> None:
                try:
                    _drain(consumer, len(msgs), line, deadline)
                except BaseException as e:  # surfaced after join
                    errors.append(e)

            threads = [
                threading.Thread(target=worker, args=(fc, f_line), daemon=True),
                threading.Thread(target=worker, args=(sink, b_line), daemon=True),
            ]
            for th in threads:
                th.start()
            t0 = _send_all(broker.producer(), msgs, float(cfg["offered_rate"]), sent_at)
            for th in threads:
                th.join()
            if errors:
                raise errors[0]
            lo = t0 + float(cfg["warmup_seconds"])
            hi = lo + float(cfg["window_seconds"])
            throughput, bronze_eps = f_line.rate(lo, hi), b_line.rate(lo, hi)
            measured = [ms for i, ms in latency_ms.items() if produced_at[i] >= lo]
        else:
            _send_all(broker.producer(), msgs, None, sent_at)
            deadline = time.time() + deadline_s
            _drain(sink, len(msgs), b_line, deadline)
            _drain(fc, len(msgs), f_line, deadline)
            throughput, bronze_eps = f_line.rate(), b_line.rate()
            measured = list(latency_ms.values())

        # baseline 2: the same online feature code in process, no broker (latency floor)
        base_store = OnlineFeatureStore(client, namespace="baseline")
        base_ms = []
        for e in [e for e in events if e["source"] == "card"][: int(cfg["baseline_events"])]:
            t = time.perf_counter()
            base_store.process(e)
            base_ms.append((time.perf_counter() - t) * 1000)

        # backfill: replay the topic from the start into a fresh bronze
        lake_replay = workdir / "replay"
        replay = BronzeSink(
            broker.consumer("backfill", [TOPIC]),
            broker.producer(),
            lake_replay / "bronze",
            batch_size=int(cfg["bronze_batch"]),
            dlq_topic=f"{DLQ}.replay",
            poll_timeout=float(cfg["poll_timeout"]),
            quarantine_root=lake_replay / "quarantine",
        )
        _drain(replay, len(msgs), _Timeline(), time.time() + deadline_s)

    live = build_lake(lake_live)
    replayed = build_lake(lake_replay)
    hash_match = (
        not live.dbt_failed
        and not replayed.dbt_failed
        and _gold_hash(lake_live) == _gold_hash(lake_replay)
    )
    con = connect(lake_live)
    try:
        silver_ids = {r[0] for r in con.execute("select event_id from silver_events").fetchall()}
    finally:
        con.close()
    late_card = [i for i in late_ids if by_id[i]["source"] == "card"]
    online_ok = {i for i, f in fc.features.items() if f is not None}

    t = cfg["thresholds"]
    p50, p99 = _pct(measured, 50), _pct(measured, 99)
    misses = []
    if not throughput >= t["throughput_eps"]:
        misses.append("throughput")
    if not p50 <= t["latency_p50_ms"]:
        misses.append("latency_p50")
    if not p99 <= t["latency_p99_ms"]:
        misses.append("latency_p99")
    correctness = {
        "duplicates_removed": _ratio(live.duplicates_removed, report.duplicates) == 1.0
        and _ratio(fc.stats["duplicates"], card_dups) == 1.0,
        "valid_records_quarantined_zero": sink.stats["quarantined"] == 0
        and sink.stats["malformed"] == report.malformed,
        "late_events_recovered": all(i in silver_ids for i in late_ids)
        and all(i in online_ok for i in late_card),
        "malformed_quarantined": sink.stats["malformed"] == report.malformed,
        "backfill_hash_match": hash_match,
    }

    def m(value: Any, **extra: Any) -> dict[str, Any]:
        return {"value": value, **extra}

    def timing(value: Any, **extra: Any) -> dict[str, Any]:
        return {"value": value, "volatile": True, **extra}

    metrics = {
        "events": m(len(events)),
        "messages": m(len(msgs)),
        "card_events": m(sum(e["source"] == "card" for e in events)),
        "agent_events": m(sum(e["source"] == "agent" for e in events)),
        "offered_rate": m(
            float(cfg["offered_rate"]) if backend == "docker" else None, unit="messages/s"
        ),
        "throughput_events_per_second": timing(
            round(throughput, 1), unit="records/s", n=f_line.total
        ),
        "bronze_throughput_events_per_second": timing(
            round(bronze_eps, 1), unit="records/s", n=b_line.total
        ),
        "producer_only_throughput_events_per_second": timing(
            round(producer_eps, 1),
            unit="messages/s",
            baseline="producer alone, unpaced",
            n=len(msgs),
        ),
        # How many samples fall in the 60 s window depends on wall-clock timing, so the count
        # is its own volatile timing metric rather than an `n` the determinism hash would see.
        "latency_p50_ms": timing(p50, unit="ms", samples="latency_window_samples"),
        "latency_p99_ms": timing(p99, unit="ms", samples="latency_window_samples"),
        "latency_window_samples": timing(len(measured), unit="records"),
        "baseline_inprocess_latency_p50_ms": timing(
            _pct(base_ms, 50), n=len(base_ms), unit="ms", baseline="online store, no broker"
        ),
        "baseline_inprocess_latency_p99_ms": timing(
            _pct(base_ms, 99), n=len(base_ms), unit="ms", baseline="online store, no broker"
        ),
        "latency_thresholds_met": timing(not {"latency_p50", "latency_p99"} & set(misses)),
        "throughput_thresholds_met": timing("throughput" not in misses),
        "throughput_latency_misses": timing(misses),
        "duplicates_injected": m(report.duplicates),
        "duplicates_removed": m(
            _ratio(live.duplicates_removed, report.duplicates), n=report.duplicates
        ),
        "duplicates_removed_online": m(_ratio(fc.stats["duplicates"], card_dups), n=card_dups),
        "late_injected": m(len(late_ids)),
        "late_events_recovered": m(
            _ratio(sum(i in silver_ids for i in late_ids), len(late_ids)), n=len(late_ids)
        ),
        "late_events_recovered_online": m(
            _ratio(sum(i in online_ok for i in late_card), len(late_card)), n=len(late_card)
        ),
        "malformed_injected": m(report.malformed),
        "malformed_quarantined": m(
            _ratio(sink.stats["malformed"], report.malformed), n=report.malformed
        ),
        "valid_records_quarantined": m(
            sink.stats["quarantined"] + max(0, sink.stats["malformed"] - report.malformed)
        ),
        "backfill_hash_match": m(hash_match),
        "preregistered_correctness_met": m(correctness),
        "correctness_misses": m(sorted(k for k, ok in correctness.items() if not ok)),
        "environment": m(_environment(backend)),
    }
    from fraudlab.data.simulator import events_hash

    env = build_envelope(
        task=cfg["task"],
        experiment=cfg["experiment"],
        seed=seed,
        config={**cfg, "backend": backend},
        data_paths=[],
        metrics=metrics,
        preregistration=PREREG,
        limitations=LIMITATIONS,
        runtime_seconds=round(time.time() - t_start, 3),
    )
    env["provenance"]["data_hash"] = events_hash(events)
    return env
