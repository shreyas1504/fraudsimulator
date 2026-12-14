"""Chaos runner: the bronze sink as its own process, optionally dying for real mid-batch.

python -m streaming.chaos --bootstrap localhost:9092 --topic transactions --bronze data/lake/bronze \\
    --die-at before_commit --die-nth 3

``--die-at`` names a sink stage (before_write, file_written_not_published, after_file,
before_commit, after_commit); at its n-th occurrence the process calls ``os._exit(137)``, as if
SIGKILLed: no exception handlers, no flush, no offset commit. Run it again without ``--die-at`` to
restart and replay from the last committed offsets.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable

KILLED_EXIT_CODE = 137  # 128 + SIGKILL


def dying_hook(
    stage: str, nth: int, die: Callable[[int], None] = os._exit
) -> Callable[[str], None]:
    seen = {"n": 0}

    def hook(s: str) -> None:
        if s == stage:
            seen["n"] += 1
            if seen["n"] == nth:
                die(KILLED_EXIT_CODE)

    return hook


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - runs as a separate process
    from streaming.broker import KafkaBroker
    from streaming.bronze_sink import BronzeSink

    ap = argparse.ArgumentParser(description="Bronze sink as a process that can die mid-batch.")
    ap.add_argument("--bootstrap", required=True)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--bronze", required=True)
    ap.add_argument("--group", default="bronze")
    ap.add_argument("--batch", type=int, default=500)
    ap.add_argument("--die-at", default=None)
    ap.add_argument("--die-nth", type=int, default=1)
    args = ap.parse_args(argv)
    broker = KafkaBroker(args.bootstrap)
    sink = BronzeSink(
        broker.consumer(args.group, [args.topic]),
        broker.producer(),
        args.bronze,
        batch_size=args.batch,
        dlq_topic=f"{args.topic}.dlq",
        fail_hook=dying_hook(args.die_at, args.die_nth) if args.die_at else None,
    )
    stats = sink.run_until_idle(max_empty_polls=3)
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
