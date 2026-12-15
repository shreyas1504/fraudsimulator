# Lab notebook: m2b-metrics (draft)

Pre-registration: docs/preregistration/m2b-metrics.md (cursor). Results: results/lab/m2b_pipeline.json
(`python experiments/m02b_pipeline_bench.py --seed 42`). Every number below is copied from that file.

## Method as run
- Stream: 200,000 events, the first by time of the card simulator (default config, 140,094 events
  over 14 days) merged with 11,000 X1 agent sessions spread over the same period (65,463 agent
  events kept); seed 42.
- Faults (deterministic, `streaming.producer.plan_messages`): 5% duplicates, 2% late (within the
  6 h lateness window), 0.1% malformed.
- Fresh `apache/kafka:3.9.0` (KRaft, 3 partitions) and `redis:7.2-alpine` containers via
  testcontainers (same images as docker-compose.lab.yml), random ports.
- Producer paced at 2,500 messages/s (fixed before measuring, so the fixed stream covers the 10 s
  warm-up and the 60 s window); bronze sink and online feature consumer in their own threads.
- Throughput: feature-consumer records/s over [warm-up, warm-up + 60 s). Latency: Kafka header
  `produced_at` to features written in Redis, card events produced after the warm-up.
- Baselines: producer alone, unpaced; online store in process with no broker (first 20,000 card
  events).
- Backfill: replay the topic from offset 0 into a fresh bronze, build gold from both; content hashes
  of gold features, labels and model inputs.

## Design change made before the measured run
The online store kept one global watermark, so a consumer reading one partition ahead could drop
another partition's on-time events (ADR-017). Now one watermark per partition; the real-Kafka parity
test asserts 0 too-late and per-partition parity.

## Results
(filled from results/lab/m2b_pipeline.json below)

| metric | value | pre-registered bar | met |
|---|---|---|---|
| sustained throughput (feature consumer, 60 s window) | 1,496.7 records/s (offered 2,500) | >= 2,000 | no (miss) |
| bronze sink throughput, same window | 2,501.1 records/s | (none) | |
| latency p50 / p99, produce -> features in Redis | 33,515 ms / 49,538 ms (n = 118,256) | <= 500 / <= 2,000 ms | no (miss) |
| baseline: producer alone | 60,515.0 messages/s | (baseline) | |
| baseline: online store in process, p50 / p99 | 0.368 / 1.378 ms (n = 20,000) | (baseline) | |
| duplicates removed (silver / online) | 1.0 of 10,171 / 1.0 of 6,847 card | 1.000 | yes |
| late events recovered (silver / online) | 1.0 of 3,977 / 1.0 of 2,644 card | 1.000 | yes |
| malformed quarantined | 1.0 of 193 | 1.000 | yes |
| valid records quarantined | 0 | 0 | yes |
| backfill hash match | true | true | yes |

Stream: 200,000 events (134,537 card, 65,463 agent), 210,364 messages with faults. Machine: arm64,
10 CPUs, Darwin 27.2.0, Docker 29.8.2. Runtime 193 s; rerun after rebasing onto main (git 3cae8b2). Timing varies between runs on this
laptop: the first run (git 944996f, before the rebase) measured 1,733 records/s and p50 24.0 s; both miss the bars.

## Reading
- Correctness holds on every item. The timing bars are missed and reported, not tuned.
- The miss is capacity, not the broker: the bronze sink keeps up with the offered 2,500 records/s
  and the producer alone sends ~60k/s, but the online feature consumer sustains ~1.5k/s, so a backlog
  builds and the latency numbers are mostly queueing (p50 ~34 s). In process with no broker the same
  feature code takes 0.37 ms per event, i.e. the gap is per-event Redis round trips through Docker
  Desktop's port forwarding plus three Python threads sharing one interpreter.
- What a follow-up could test (new pre-registration, not this result): pipelining Redis calls per
  batch, one process per consumer, Redis on the host network.
