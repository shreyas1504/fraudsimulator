# ADR-017: At-least-once delivery with idempotent deduplication downstream

- Status: accepted
- Date: 2026-12-15
- Task: m2b-streaming

## Context
Producers retry and consumers crash, so the stream carries duplicates and re-deliveries. Exactly-once across Kafka,
Parquet files and Redis would need transactions spanning all three, which none of the free sinks support.

## Options considered
- At-least-once delivery, with deduplication by event id downstream.
- Kafka transactions (exactly-once within Kafka) plus two-phase commits into the sinks.
- At-most-once delivery (commit before processing).

## Decision
- Consumers commit offsets explicitly, and only after the batch's side effects are durable: bronze commits after the
  Parquet write and the dead-letter flush; the feature consumer commits after its Redis writes. A crash before the
  commit re-delivers the batch, so nothing is lost.
- Bronze keeps duplicates (raw is raw); silver removes them by `event_id` ([ADR-015](ADR-015-dbt.md)). Bronze file
  names come from the batch's offset ranges, so re-delivering a batch overwrites its own file.
- The feature consumer is idempotent: a Redis `SET NX` key per event id, kept for the retention horizon, turns
  duplicates and re-deliveries into no-ops.
- Malformed events and events beyond the allowed lateness go to a dead-letter topic with the reason and the source
  topic, partition and offset.

## Why not the others
- Kafka transactions give exactly-once only inside Kafka; extending it to Parquet and Redis would need our own
  two-phase commit, which is harder to get right than deduplication.
- At-most-once is simple but loses data on every crash, which the chaos test exists to rule out.

## Evidence
- `streaming/bronze_sink.py`, `streaming/feature_consumer.py`, `streaming/chaos.py`, and the crash tests in
  `tests/fraudlab/m2b_chaos` (a kill at each stage, including a real process kill on Kafka; silver ends exactly once).
- Benchmark: `results/lab/m2b_pipeline.json#metrics.duplicates_removed` and
  `results/lab/m2b_pipeline.json#metrics.duplicates_removed_online`.

## Consequences
- Simple and testable, on the in-memory broker and on real Kafka.
- Event-time features depend on consumption order. A consumer reading a backlog can run one partition ahead of another,
  so the online store keeps one watermark per partition; a single global watermark dropped on-time events in the
  real-Kafka test before this was changed.
- Deduplication keys cost Redis memory: one small key per event for the retention horizon.

## Revisit when
A sink is added that supports transactions with Kafka natively, or the memory for deduplication keys becomes a limit.
