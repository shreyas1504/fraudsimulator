# Launch 2: the data pipeline

Version 2.0.0. All data is simulated; nothing here is a production system. Every number below is read from a file in
`results/` and carries its provenance (git SHA, config hash, data hash, seed).

## What shipped

- **A card-payment simulator and one feature definition, online and offline (M2).** Four velocity features are defined
  once and computed two ways: online with Redis sorted sets and offline with one DuckDB query. A full replay of the
  simulated stream compares them on 139,945 events and finds 0 mismatches.
  Source: `results/lab/m2_parity.json`.
- **A streaming pipeline on free software (M2b).** Apache Kafka in KRaft mode and Redis 7.2, both free images; Redpanda
  was rejected because its licence is not OSI-approved ([ADR-011](../decisions/ADR-011-broker.md)). Events land in an
  append-only bronze layer. dbt-duckdb builds silver (deduplicated, late events in their own day) and gold (features,
  labels as of each day, model inputs) as plain Parquet files ([ADR-013](../decisions/ADR-013-duckdb-parquet.md),
  [ADR-014](../decisions/ADR-014-plain-parquet.md), [ADR-015](../decisions/ADR-015-dbt.md)).
- **Data contracts and checks (M2b).** A Pandera ingestion contract quarantines untrustworthy rows instead of crashing
  the run ([ADR-016](../decisions/ADR-016-pandera.md)). Five table checks run after every build; three of them block
  the model when they fail. What to do when a check fails is in the
  [pipeline runbook](../runbooks/dagster-checks.md).
- **Orchestration (M2b).** Dagster assets with daily partitions, backfills and blocking checks
  ([ADR-012](../decisions/ADR-012-dagster.md)). `make lab-backfill` runs without a UI, and `make lab-dagster` opens the
  same assets in the Dagster UI.
- **Agent sessions through the same pipeline (M2b).** AgentGuard's simulated agent payments share the card events'
  schema and flow through the same broker, bronze, silver and gold.
- **One chaos test (M2b).** The bronze consumer is killed at each stage of a batch, including a real process kill on
  Kafka, and restarted; silver ends up exactly once and identical to a run without the crash. Delivery is at least once
  with deduplication downstream ([ADR-017](../decisions/ADR-017-at-least-once.md)). Recovery steps are in the runbook.
- **The pipeline benchmark (M2b).** All five correctness requirements were met: duplicates removed, late events
  recovered, malformed records quarantined, no valid record quarantined, and a backfill rebuilt from bronze that
  matches the streamed tables bit for bit. Source: `results/lab/m2b_pipeline.json`.
- **Protocol adapters for AgentGuard (X5).** AP2, x402 and ACP payments are mapped onto the one canonical mandate
  (`agentguard/adapters/`), and each adapter states what its protocol has no equivalent for.
- **Process.** Branches are brought up to date with main before each gate, and only the merge queue merges (see the
  "Working in parallel without hiccups" section of [`docs/PLAN.md`](../PLAN.md)). Coverage for single-file modules is
  measured by path. Amendments to a pre-registration are a separate, recorded section.

## What did not work

These are the pre-registered thresholds that were missed. Each is also in the `## Result` section of its
pre-registration. Nothing was retuned after the fact.

- `m2b_pipeline: throughput_thresholds_met`. Sustained throughput is 603.3 records/s against a bar of 2,000, at an
  offered rate of 2,500 messages/s. The online feature consumer is the bottleneck. In the same window the bronze sink
  kept up at 2,508.6 records/s, and the producer alone sends 54,741.0 messages/s.
- `m2b_pipeline: latency_thresholds_met`. End-to-end latency is 124758.771 ms at p50 and 168918.786 ms at p99, against
  bars of 500 ms and 2,000 ms. Because the feature consumer falls behind, these figures are mostly time spent waiting in
  the backlog. The same feature code without the broker takes 0.354 ms at p50.

Both timing numbers depend on the machine and its load, so they are marked volatile and are outside the results hash.
The measured run was on a fully loaded laptop. The owner's lab notebook records two runs under lighter load that also
missed both bars.

## How to reproduce

```
make setup
make doctor reproduce
python experiments/m02_parity.py --seed 42
python experiments/m02b_pipeline_bench.py --seed 42   # needs Docker
make lab-backfill
python scripts/launch_gate.py --launch 2 --full
```

The parity run and the backfill need no Docker. The benchmark starts its own Kafka and Redis containers; expect the
timing numbers to differ on your machine, and the correctness numbers to be identical.
