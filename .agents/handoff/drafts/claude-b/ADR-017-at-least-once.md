# ADR-017 (draft): at-least-once delivery with idempotent dedup downstream

Status: proposed (draft by claude-b for the integrator to finalize into docs/decisions/)
Task: m2b-streaming

## Context
Producers retry and consumers crash, so the stream carries duplicates and re-deliveries. Exactly-once across Kafka,
Parquet files and Redis would need transactions spanning all three, which none of the free sinks support.

## Decision
- Consumers commit offsets explicitly and only after the batch's side effects are durable: bronze commits after the
  Parquet write and the DLQ flush; the feature consumer commits after its Redis writes and the DLQ flush. A crash
  before the commit re-delivers the batch; nothing is lost (tests crash before the write and between write and commit).
- Bronze keeps duplicates (raw is raw); silver removes them by `event_id` (task m2b-lakehouse-dbt). Bronze file names
  derive from the batch's offset ranges, so re-delivering an identical batch overwrites its own file.
- The feature consumer is idempotent: a Redis `SET NX` key per event id (kept for the retention horizon) makes
  producer duplicates and re-deliveries no-ops.
- Malformed events (bad JSON, contract violations) and events beyond the allowed lateness go to `transactions.dlq`
  with headers: reason and source topic, partition and offset.

## Consequences
- + Simple and testable; at-least-once semantics are shown on the fake broker and on real Kafka.
- - Event-time features depend on consumption order. A consumer reading a backlog can run one partition hours ahead of
  another in event time; with a single global watermark, some on-time events on the slower partition are then dropped
  as too late (seen in the real-Kafka integration test; the in-memory broker models a consumer keeping up with a live
  stream). Fix when it matters: per-partition watermarks (watermark = min over partitions), as stream processors do.
- - Dedup keys cost memory in Redis (one small key per event for the retention horizon).
