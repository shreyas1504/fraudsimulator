# Lab notebook entry (draft for docs/lab-notebook.md): M2b streaming, 2026-12-14

- Built producer (faults: duplicates, late, malformed), bronze sink and feature consumer against one broker interface,
  then ran the same code on apache/kafka 3.9 (KRaft) and redis 7.2 through testcontainers.
- Surprise 1: Kafka 3.9 exits at start if a listener on `0.0.0.0` would be advertised (the controller listener is
  derived from `listeners`). Empty host (`PLAINTEXT://:9092`) fixes it.
- Surprise 2: partition skew vs a global watermark. My first fake broker interleaved partitions record by record;
  a busier partition's k-th record is earlier in event time than a quieter one's, so the quiet partition raced ahead
  and on-time events were dropped as too late. The fake now delivers in send order (a consumer keeping up); the real
  Kafka test allows such drops and checks that none are lost or doubled. Per-partition watermarks are the real fix
  (ADR-017).
- Bug found in M2's simulator: merchant collusion assumed periods of at least two days; fixed (refund window capped
  at half the period), shipped default unchanged (same refund window at 14 days), regression test added.
- Merge-queue note: lab tasks need the `lab` extra in the queue's venv (REQ-2).
