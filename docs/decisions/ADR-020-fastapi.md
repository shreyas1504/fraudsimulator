# ADR-020: FastAPI for the scoring service, not Flask or gRPC

- Status: accepted
- Date: 2026-12-23
- Task: m7-serving

## Context
M7 serves the lab's model as a local service: a `payment_attempt` event comes in, the card's online features are read
and updated in Redis (the M2 definitions), a model scores it, and M4's expected-cost policy picks approve, step-up or
decline. The service must validate input against the shared JSON Schema, return a decision that validates against the
`decision_policy` contract, report p50/p99 latency including the feature lookup, and run free in docker-compose with
Redis 7.2.

## Options considered
- FastAPI (ASGI, typed request and response models, OpenAPI docs generated from the code).
- Flask (WSGI, minimal, hand-written validation).
- gRPC with protobuf messages.

## Decision
`api/app.py` is a FastAPI app built by `create_app(redis_client, model, policy, namespace)`. `/score` validates the body
against `contracts/schemas/payment_attempt.schema.json` (422 when off-schema or without a card), reads features through
`OnlineFeatureStore` (409 when the event is too late), scores with the committed logistic model (`api/model.json`) and
returns the M4 decision with the features, model version and timings. `/health` pings Redis. The benchmark
(`api/bench.py`) drives the same app through FastAPI's test client.

## Why not the others
- Flask: fine for a service this small, but the response model, validation errors and API docs would be written by hand,
  and the test client would not be the same object the server runs.
- gRPC: faster on the wire and strongly typed, but the shared contracts are JSON Schemas, so protobuf would be a second
  schema to keep in sync, and curl, the browser docs and the Streamlit app could no longer call it directly.

## Evidence
- Online features served through `/score` equal the offline DuckDB definitions on every replayed request:
  `results/serving/m7_serving.json#metrics.feature_mismatches`, with the request count in
  `results/serving/m7_serving.json#metrics.requests`.
- Latency including the feature lookup is recorded as volatile timing metrics:
  `results/serving/m7_serving.json#metrics.latency_p99_ms`,
  `results/serving/m7_serving.json#metrics.feature_lookup_latency_p99_ms`.
- Contract tests, schema in and schema out: `tests/root/m7_serving/test_serving.py`.
- The incident replay in `api/incident.py` runs three full replays through the same `/score` app:
  `results/serving/m7_incident.json#metrics.undetected_excess_cost_usd`.

## Consequences
Validation, docs and tests come with the framework, and the service is one process plus Redis. The latency numbers are
in-process (test client, no network hop), which the results file states as a limitation. The service is local only;
it is not deployed publicly (docs/PLAN.md, "Live deployment").

## Revisit when
Revisit if the service has to sit on a hot payment path with a strict latency budget across a network, where gRPC's
binary framing and streaming would matter, or if callers outside Python need a generated typed client.
