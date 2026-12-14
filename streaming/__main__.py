"""``python -m streaming demo``: simulator -> topic (with faults) -> bronze Parquet + Redis features.

python -m streaming demo --memory                  # in-memory broker + fakeredis (no Docker)
make lab-up && python -m streaming demo            # apache/kafka + redis:7.2 from docker-compose.lab.yml
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

from fraudlab.data.simulator import load_config, simulate
from fraudlab.features.online_redis import OnlineFeatureStore
from streaming.bronze_sink import DLQ_TOPIC, BronzeSink
from streaming.feature_consumer import FeatureConsumer
from streaming.producer import FaultConfig, publish

ROOT = Path(__file__).resolve().parents[1]
TOPIC = "transactions"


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
    ap = argparse.ArgumentParser(description="Run the lab streaming pipeline once.")
    ap.add_argument("command", choices=["demo"])
    ap.add_argument("--memory", action="store_true", help="in-memory broker and fakeredis")
    ap.add_argument("--bootstrap", default="localhost:9092")
    ap.add_argument("--redis", default="redis://localhost:6379/0")
    ap.add_argument("--bronze", default=str(ROOT / "data" / "lake" / "bronze"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    args = ap.parse_args(argv)

    events = simulate(load_config(overrides=_overrides(args.set)), args.seed).events
    if args.memory:
        import fakeredis

        from streaming.broker import InMemoryBroker

        broker: Any = InMemoryBroker()
        client: Any = fakeredis.FakeRedis()
    else:  # pragma: no cover - needs the docker-compose services
        from redis import Redis

        from streaming.broker import KafkaBroker

        broker = KafkaBroker(args.bootstrap)
        client = Redis.from_url(args.redis)
    broker.create_topic(TOPIC, 3)
    broker.create_topic(DLQ_TOPIC, 1)
    produced = publish(broker.producer(), TOPIC, events, seed=args.seed, faults=FaultConfig())
    bronze = BronzeSink(broker.consumer("bronze", [TOPIC]), broker.producer(), args.bronze)
    bronze.run_until_idle(max_empty_polls=1 if args.memory else 3)
    feats = FeatureConsumer(
        broker.consumer("features", [TOPIC]), broker.producer(), OnlineFeatureStore(client)
    )
    feats.run_until_idle(max_empty_polls=1 if args.memory else 3)
    print(
        json.dumps(
            {"produced": produced.__dict__, "bronze": bronze.stats, "features": feats.stats},
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
