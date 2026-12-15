# ADR-011: Apache Kafka in KRaft mode as the local broker, not Redpanda or Kinesis

- Status: accepted
- Date: 2026-12-15
- Task: m2b-streaming

## Context
The plan named Redpanda for the event stream. The project rule is free infrastructure with free licences, enforced by
`make doctor` ([ADR-025](ADR-025-free-infrastructure-only.md)). Redpanda Community Edition is under the Business Source
Licence (source-available, not OSI-approved), so `doctor` rejects its image (decision D-2). The broker also has to run
in CI without Docker.

## Options considered
- Redpanda: Kafka API, a single binary, no JVM.
- Apache Kafka (Apache-2.0) in single-node KRaft mode, no ZooKeeper.
- Amazon Kinesis or Confluent Cloud: managed services.
- An in-process queue only.

## Decision
`docker-compose.lab.yml` runs the `apache/kafka:3.9.0` image in KRaft mode, with `redis:7.2-alpine` for online
features (Redis after 7.2 is not OSI-licensed; `valkey/valkey` is the drop-in alternative). All code talks to one small
broker interface (`streaming/broker.py`) with two implementations: an in-memory fake for CI and a confluent-kafka
client for Docker.

## Why not the others
- Redpanda would have been lighter on a laptop, but its licence fails `make doctor`. It speaks the Kafka API, so it
  stays a drop-in for anyone whose licence policy allows it.
- Kinesis and Confluent Cloud cost money and need an account and a key.
- An in-process queue alone would not show real offsets, consumer groups or delivery semantics, which the chaos test
  depends on.

## Evidence
- `scripts/doctor.py` names the Redpanda image as non-free; `docker-compose.lab.yml` uses only free images.
- The same pipeline code runs on both brokers: `tests/fraudlab/m2b_streaming` (the real-broker tests skip without
  Docker).
- The pipeline benchmark ran on this broker: `results/lab/m2b_pipeline.json#metrics.environment`.

## Consequences
- Free and OSI-licensed end to end, and the same code path in CI (fake) and locally (real broker).
- KRaft configuration is verbose; it lives once in the compose file and the test helper. Kafka 3.9 refuses to
  advertise a `0.0.0.0` controller listener, so listeners use an empty host (`PLAINTEXT://:9092`).
- A JVM broker uses more memory than Redpanda would; acceptable for a single-node lab.

## Revisit when
Redpanda (or another Kafka-compatible broker) is released under an OSI-approved licence, or the lab needs more than
one broker node.
