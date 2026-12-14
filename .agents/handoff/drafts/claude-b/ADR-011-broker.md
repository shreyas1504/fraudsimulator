# ADR-011 (draft): Apache Kafka (KRaft) as the local broker, not Redpanda or Kinesis

Status: proposed (draft by claude-b for the integrator to finalize into docs/decisions/)
Task: m2b-streaming

## Context
The plan named Redpanda for the event stream. The project rule is $0 infrastructure with free licences, enforced by
`make doctor`. Redpanda Community Edition is under the Business Source Licence (source-available, not OSI-approved),
so `doctor` rejects the `redpandadata/redpanda` image (D-2). Kinesis is a paid managed service.

## Decision
Use the Apache-2.0 `apache/kafka:3.9.0` image in single-node KRaft mode (no ZooKeeper) in `docker-compose.lab.yml`,
with `redis:7.2-alpine` for online features (Redis > 7.2 is RSAL/SSPL; `valkey/valkey` is the drop-in alternative).
All code talks to a small broker interface (`streaming/broker.py`) with two implementations: an in-memory fake for CI
and a confluent-kafka client for Docker. Redpanda speaks the Kafka API, so it stays a drop-in alternative for anyone
whose licence policy allows it.

## Consequences
- + Free and OSI-licensed end to end; `make doctor` passes with the compose file present (tested).
- + Same code path in CI (fake) and locally (real broker); integration tests run the real broker through
  testcontainers and skip when Docker is absent.
- - KRaft config is verbose; it lives once in `kafka_kraft_env()` and the compose file. One gotcha recorded:
  Kafka 3.9 refuses to advertise a `0.0.0.0` controller listener, so listeners use an empty host (`PLAINTEXT://:9092`).
- - JVM broker uses more memory than Redpanda on a laptop; acceptable for a single-node lab.

## Alternatives considered
- Redpanda: rejected (BSL). Kinesis / Confluent Cloud: paid. In-process queue only: would not show real offsets,
  consumer groups or delivery semantics.
