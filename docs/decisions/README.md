# Architecture decision records

One file per decision actually made, in the [template](TEMPLATE.md) order: context, options considered,
decision, why not the others, evidence, consequences, revisit when. Evidence links point at files in this
repository, and every `results/...json#key` link is checked by `tests/root/adrs`, so an ADR cannot cite a
result that does not exist. Numbers quoted here come from those results files.

| ADR | Decision | Status |
| --- | --- | --- |
| [000](ADR-000-product-first-lab-second.md) | Ship the product first, the lab second, and hold the cut line | accepted |
| [001](ADR-001-time-split.md) | Time-ordered split instead of a random split | accepted |
| [002](ADR-002-metrics.md) | PR-AUC, recall at a fixed false-positive rate and cost, not accuracy or ROC-AUC | accepted |
| [003](ADR-003-isotonic-vs-platt.md) | Choose between isotonic and Platt calibration by cross-fitted Brier score | accepted |
| [004](ADR-004-three-way-policy.md) | An amount-aware three-way expected-cost policy instead of a single threshold | accepted |
| [005](ADR-005-gbdt-vs-deep-learning.md) | Gradient-boosted trees, not deep learning, for tabular fraud scoring | accepted |
| [006](ADR-006-own-simulator.md) | Build our own card simulator in addition to the public datasets | accepted |
| [007](ADR-007-exploration-ipw.md) | Random exploration plus IPW to measure fraud when labels come from our own alerts | accepted |
| [008](ADR-008-split-conformal-vs-tuned-threshold.md) | Class-conditional split conformal for the false-alert budget, not a tuned threshold | accepted |
| [009](ADR-009-grounded-facts-packet-verifier.md) | A grounded facts packet plus a rule verifier, not free-form LLM memos or RAG | accepted |
| [010](ADR-010-heapq-des-vs-simpy.md) | A heapq discrete-event simulation instead of SimPy | accepted |
| [011](ADR-011-broker.md) | Apache Kafka in KRaft mode as the local broker, not Redpanda or Kinesis | accepted |
| [012](ADR-012-dagster.md) | Dagster, not Airflow or Prefect, for the lab pipeline | accepted |
| [013](ADR-013-duckdb-parquet.md) | DuckDB over Parquet for the lab lakehouse | accepted |
| [014](ADR-014-plain-parquet.md) | Plain Parquet, not Iceberg or Delta Lake | accepted |
| [015](ADR-015-dbt.md) | dbt (dbt-duckdb) for silver and gold | accepted |
| [016](ADR-016-pandera.md) | Pandera, not Great Expectations, for data contracts | accepted |
| [017](ADR-017-at-least-once.md) | At-least-once delivery with idempotent deduplication downstream | accepted |
| [018](ADR-018-redis-sorted-sets.md) | Redis sorted sets for online velocity features, not Feast | accepted |
| [019](ADR-019-streamlit-on-precomputed-results.md) | Streamlit on precomputed results, not a Next.js app or live retraining | accepted |
| [020](ADR-020-fastapi.md) | FastAPI for the scoring service, not Flask or gRPC | accepted |
| [021](ADR-021-agent-payment-firewall.md) | An agent-payment firewall over the other frontier options | accepted |
| [022](ADR-022-agent-payment-spec.md) | Model AP2-style signed mandates; other protocols are adapters | accepted |
| [023](ADR-023-ed25519.md) | Ed25519, not ECDSA, for mandate signatures | accepted |
| [024](ADR-024-rules-first-intent-verifier.md) | Rules-first intent verifier; an LLM only for ambiguous matches | accepted |
| [025](ADR-025-free-infrastructure-only.md) | Free infrastructure only | accepted |
| [026](ADR-026-canonical-mandate-and-adapters.md) | One canonical mandate schema; protocols plug in through adapters | accepted |
| [027](ADR-027-hash-chained-decision-log.md) | Hash-chained decision log rather than plain logging | accepted |
| [028](ADR-028-in-process-demo.md) | An in-process real demo rather than a hosted backend | accepted |

ADR-011 to ADR-018 came with launch 2, ADR-003 to ADR-010 with launch 3, and ADR-019 and ADR-020 with launch 4.
