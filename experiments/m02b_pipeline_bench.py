"""m2b-metrics: streaming pipeline benchmark (pre-registered: docs/preregistration/m2b-metrics.md).

python experiments/m02b_pipeline_bench.py --seed 42                 # Docker (Kafka + Redis 7.2)
python experiments/m02b_pipeline_bench.py --seed 42 --backend memory --out /tmp/x.json
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts.results import write_results  # noqa: E402
from pipeline.bench import load_config, run_bench  # noqa: E402

OUT = ROOT / "results" / "lab" / "m2b_pipeline.json"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--backend", choices=["docker", "memory"], default="docker")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="m2b-bench-") as work:
        env = run_bench(load_config(), seed=args.seed, backend=args.backend, workdir=work)
    write_results(args.out, env)
    m = env["metrics"]
    print(
        f"throughput {m['throughput_events_per_second']['value']} rec/s, "
        f"latency p50 {m['latency_p50_ms']['value']} ms p99 {m['latency_p99_ms']['value']} ms, "
        f"misses {m['throughput_latency_misses']['value']}, "
        f"correctness misses {m['correctness_misses']['value']}, "
        f"backfill match {m['backfill_hash_match']['value']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
