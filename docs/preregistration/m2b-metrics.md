# Pre-registration: m2b-metrics

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
What throughput and end-to-end latency does the local streaming pipeline sustain, and does it handle duplicates, late events, malformed records and backfill correctly?

## Hypothesis
The single-node pipeline sustains a few thousand events per second on a laptop with sub-second median latency from produce to feature visible in Redis, removes injected duplicates exactly, recovers late events inside the lateness window, quarantines exactly the malformed records, and reproduces its tables bit for bit on backfill.

## Metrics
- **Sustained events per second** over a 60-second run (after a 10-second warm-up).
- **End-to-end latency** p50 and p99: event produced to its features visible in Redis (or the Redis-compatible store).
- **Duplicates removed**: injected duplicates removed / injected (5% of events duplicated).
- **Late events recovered**: late events (arriving up to the lateness window after event time, 2% of events) correctly included / injected.
- **Records quarantined**: injected malformed records quarantined / injected, and the number of valid records quarantined (should be 0).
- **Backfill hash match**: hash of the gold tables rebuilt from the bronze log equals the hash of the streamed tables (true or false).
- Machine, Python version and container image versions recorded in provenance. Timing metrics are marked volatile.

## Success threshold
All fixed now:
1. Sustained throughput >= 2,000 events per second.
2. End-to-end latency p50 <= 500 ms and p99 <= 2,000 ms.
3. Duplicates removed = 1.000 and valid records quarantined = 0.
4. Late events recovered = 1.000 within the lateness window, and malformed quarantined = 1.000.
5. Backfill hash match is true.
Thresholds 1 and 2 are priors for a single-node laptop run; 3 to 5 are correctness requirements.

## Data and split
Simulated events from the lab simulator (card) and the agent simulator (agent sessions routed through the same pipeline), a fixed stream of 200,000 events, seed 42, with the fault injections above applied by a deterministic injector. No train/test split.

## Method
Start the compose stack (Apache Kafka image, Valkey or Redis 7.2, no paid image), run the injector and producer, measure per the metrics, rebuild from bronze, compare hashes, write `results/lab/m2b_pipeline.json`.

## Baselines
Direct in-process scoring of the same events without the broker (the floor for latency); throughput of the producer alone.

## What would count as a miss
- Throughput or latency below the bars: reported as a miss with the measured value; not tuned after the fact.
- Any correctness item (3 to 5) failing: a bug, fixed before the result is recorded, with the failing case in the handoff.

## Limitations
A single node on a laptop shared with other jobs; the numbers are not a capacity claim. Latency includes only the local broker and store. Chaos behaviour is measured separately (`m2b-chaos`).

## Result
Measured by `experiments/m02b_pipeline_bench.py` (seed 42) on 200,000 events (210,364 messages with faults), against
`apache/kafka:3.9.0` and `redis:7.2-alpine`: `results/lab/m2b_pipeline.json`. Timing values are volatile (they vary with
machine load and are outside the results hash); the correctness values are deterministic.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Sustained throughput >= 2,000 events/s | 603.3 records/s through the online feature consumer at an offered 2,500 messages/s | **missed** |
| 2 | Latency p50 <= 500 ms and p99 <= 2,000 ms | p50 124758.771 ms, p99 168918.786 ms (118,233 samples) | **missed** |
| 3 | Duplicates removed = 1.000 and valid records quarantined = 0 | 1.0 of 10,171 injected; 0 valid records quarantined | met |
| 4 | Late events recovered = 1.000 and malformed quarantined = 1.000 | 1.0 of 3,977 late; 1.0 of 193 malformed | met |
| 5 | Backfill hash match | true | met |

Overall: partly met. Every correctness requirement holds; both timing bars are missed and are reported, not tuned.

The miss is the online feature consumer's capacity, not the broker. In the same window the bronze sink kept up at
2,508.6 records/s, and the producer alone sends 54,741.0 messages/s. The feature consumer fell behind the offered rate, a
backlog built, and the latency figures are mostly queueing time. The same feature code in process, without the broker,
takes 0.354 ms at p50 and 1.061 ms at p99. The owner's lab notebook records two more runs under lighter load; both also
missed the bars. Ideas for a follow-up (batched Redis calls, one process per consumer) need a new pre-registration.
