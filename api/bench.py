"""m7-serving benchmark: fit and save the model, then replay a deterministic slice of cards through
``/score`` in event-time order and record p50/p99 latency including the feature lookup.

The latency numbers are wall-clock and marked volatile (outside the results hash); everything
else (model metrics, feature parity with the offline definitions, action counts) is fixed by the
seed. ``REDIS_URL`` set: the lookups hit that server (e.g. ``docker compose up redis``);
otherwise an in-process fakeredis.

    python -m api.bench --seed 42
"""

from __future__ import annotations

import argparse
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

from api.app import create_app, redis_from_env
from api.model import MODEL_PATH
from api.train import TRAIN_SHARE, card_stream, fit, split_ts
from contracts.results import build_envelope, write_results

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "serving" / "m7_serving.json"
CARD_STRIDE = 20


def _pct(values: list[float], q: float) -> float:
    return round(float(np.percentile(values, q)), 3)


def _timing(value: float) -> dict[str, Any]:
    return {"value": value, "unit": "ms", "volatile": True}


def run(
    seed: int = 42,
    out: str | Path = OUT,
    card_stride: int = CARD_STRIDE,
    model_out: str | Path = MODEL_PATH,
) -> dict[str, Any]:
    from fraudlab.features.offline_duckdb import offline_features

    t0 = time.time()
    model, model_metrics = fit(seed)
    model.save(model_out)

    events = card_stream(seed)
    cut = split_ts(events)
    cards = set(sorted({e["card_id"] for e in events})[::card_stride])
    subset = [e for e in events if e["card_id"] in cards]
    offline = offline_features(subset)

    client = redis_from_env()
    namespace = f"bench-{seed}"
    for key in client.scan_iter(f"{namespace}:*"):
        client.delete(key)
    http = TestClient(create_app(redis_client=client, model=model, namespace=namespace))
    backend = type(client).__module__.split(".")[0]

    latency, lookup = [], []
    mismatches = 0
    actions: Counter[str] = Counter()
    test_outcomes: Counter[str] = Counter()
    for e in subset:
        body = {k: v for k, v in e.items() if k != "ground_truth"}
        start = time.perf_counter()
        r = http.post("/score", json=body)
        latency.append((time.perf_counter() - start) * 1000)
        r.raise_for_status()
        res = r.json()
        lookup.append(res["timing"]["feature_lookup_ms"])
        want = offline[e["event_id"]]
        if want is None or any(
            abs(res["features"][k] - (1.0 if v is None else v)) > 1e-9 for k, v in want.items()
        ):
            mismatches += 1
        action = res["decision"]["action"]
        actions[action] += 1
        if e["event_ts"] >= cut:
            fraud = "fraud" if e["ground_truth"]["is_fraud"] else "legit"
            test_outcomes[f"{fraud}_{action}"] += 1

    n = len(subset)
    metrics: dict[str, dict[str, Any]] = {
        "latency_p50_ms": _timing(_pct(latency, 50)),
        "latency_p99_ms": _timing(_pct(latency, 99)),
        "feature_lookup_latency_p50_ms": _timing(_pct(lookup, 50)),
        "feature_lookup_latency_p99_ms": _timing(_pct(lookup, 99)),
        "requests": {"value": n, "unit": "requests"},
        "cards": {"value": len(cards)},
        "feature_mismatches": {"value": mismatches, "n": n, "baseline": "offline DuckDB features"},
        "actions": {"value": dict(sorted(actions.items()))},
        "test_period_outcomes": {"value": dict(sorted(test_outcomes.items()))},
        "model_version": {"value": model.version},
        "online_backend": {"value": backend},
        **{k: {"value": v} for k, v in model_metrics.items()},
    }
    env = build_envelope(
        task="m7-serving",
        experiment="m7_serving_latency",
        seed=seed,
        config={
            "card_stride": card_stride,
            "train_share": TRAIN_SHARE,
            "model": model.to_dict(),
            "costs": "configs/lab/costs.yaml",
            "backend": backend,
        },
        data_paths=[],
        metrics=metrics,
        preregistration=None,
        limitations=[
            "Latency is measured in-process through FastAPI's TestClient: it includes request "
            "validation, the Redis feature lookup and update, the model and the policy, but no "
            "network hop between client and API.",
            "With REDIS_URL unset the store is fakeredis, so feature-lookup latency understates a "
            "networked Redis; set REDIS_URL to measure against Redis 7.2 (docker-compose.yml).",
            "Simulated data only; labels are the simulator's ground truth with no chargeback delay.",
            "One machine and one seed; the latency numbers are volatile and not part of the "
            "results hash.",
        ],
        runtime_seconds=round(time.time() - t0, 3),
    )
    write_results(out, env)
    return env


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--card-stride", type=int, default=CARD_STRIDE)
    args = ap.parse_args(argv)
    env = run(seed=args.seed, out=args.out, card_stride=args.card_stride)
    m = env["metrics"]
    print(
        f"m7-serving: {m['requests']['value']} requests, p50 {m['latency_p50_ms']['value']} ms, "
        f"p99 {m['latency_p99_ms']['value']} ms, feature mismatches "
        f"{m['feature_mismatches']['value']} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
