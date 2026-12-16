"""FastAPI ``/score``: payment_attempt in, three-way decision out.

Per request: validate the event against the shared schema, read and update the card's online
features in Redis (M2 definitions), score with the committed logistic model, and pick the action
with the lowest expected cost (M4 policy, ``configs/lab/costs.yaml``). ``REDIS_URL`` selects the
store (docker-compose points it at Redis 7.2); without it the process uses an in-memory fakeredis.

Run: ``uvicorn api.app:app`` (``make serve``) or ``docker compose up``.
"""

from __future__ import annotations

import os
import time
from dataclasses import replace
from typing import Annotated, Any

from fastapi import Body, FastAPI, HTTPException
from jsonschema import ValidationError
from pydantic import BaseModel

from api.model import ServingModel, feature_row
from contracts.validate import validate
from fraudlab.decision.costs import load_costs
from fraudlab.decision.policy import ThreeWayPolicy
from fraudlab.features.online_redis import OnlineFeatureStore

NAMESPACE = "serve"


class Timing(BaseModel):
    feature_lookup_ms: float
    total_ms: float


class ScoreResponse(BaseModel):
    event_id: str
    decision: dict[str, Any]
    features: dict[str, float]
    model_version: str
    timing: Timing


def redis_from_env() -> Any:
    url = os.environ.get("REDIS_URL")
    if not url:
        import fakeredis

        return fakeredis.FakeRedis()
    import redis

    return redis.Redis.from_url(url)


def create_app(
    redis_client: Any = None,
    model: ServingModel | None = None,
    policy: ThreeWayPolicy | None = None,
    namespace: str = NAMESPACE,
) -> FastAPI:
    client = redis_client if redis_client is not None else redis_from_env()
    store = OnlineFeatureStore(client, namespace=namespace)
    model = model or ServingModel.load()
    policy = policy or ThreeWayPolicy(load_costs())
    app = FastAPI(title="AgentGuard scoring", version=model.version)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "model_version": model.version, "redis": bool(client.ping())}

    @app.post("/score", response_model=ScoreResponse)
    def score(event: Annotated[dict[str, Any], Body()]) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            validate(event, "payment_attempt")
        except ValidationError as err:
            raise HTTPException(422, f"not a payment_attempt event: {err.message}") from None
        if not event.get("card_id"):
            raise HTTPException(422, "card_id is required: /score serves card payments")
        t1 = time.perf_counter()
        online = store.process(event)
        lookup_ms = (time.perf_counter() - t1) * 1000
        if online is None:
            raise HTTPException(
                409, "event is too late: older than the allowed lateness behind the watermark"
            )
        row = feature_row(event, online)
        decision = policy.decide(
            model.probability(row), int(event["amount_cents"]), {"event_id": event["event_id"]}
        )
        total_ms = (time.perf_counter() - t0) * 1000
        return {
            "event_id": event["event_id"],
            "decision": replace(decision, latency_ms=round(total_ms, 3)).to_dict(),
            "features": row,
            "model_version": model.version,
            "timing": {"feature_lookup_ms": round(lookup_ms, 3), "total_ms": round(total_ms, 3)},
        }

    return app


def __getattr__(name: str) -> Any:
    if name == "app":  # built on first use, so importing this module opens no connection
        return create_app()
    raise AttributeError(name)
