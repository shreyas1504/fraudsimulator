# m2b-streaming: M2b Kafka-API streaming: producer, bronze sink, feature consumer, dead-letter topic

## Owner
claude-b  (launch 2, priority 4)

## Depends on
- m2-simulator

## Goal
Producer publishes simulator events to a Kafka-API topic (injecting ~0.5% duplicates, ~2% late events up to 6 h out of order, ~0.1% malformed). Bronze sink batches Parquet by event_date with at-least-once delivery, committing offsets only after each write. Feature consumer updates Redis in event time; malformed events go to `transactions.dlq`. BROKER: use the Apache-2.0 `apache/kafka` image (KRaft) in docker-compose.lab.yml, NOT Redpanda (Business Source Licence, rejected by `make doctor`; Kafka API compatible, so the code is portable). Unit tests use an in-memory fake broker; integration tests use testcontainers and skip when Docker is absent.

## Files allowed
Task focus:
- streaming/**
- docker-compose.lab.yml

Everything the owner may touch (enforced by `scripts/check_ownership.py`, branch `agent/claude-b/m2b-streaming`):
- `fraudlab/**`
- `streaming/**`
- `pipeline/**`
- `dbt/**`
- `tests/fraudlab/**`
- `experiments/m*`
- `experiments/m*/**`
- `configs/lab/**`
- `results/lab/**`
- `mk/lab.mk`
- `docker-compose.lab.yml`
- `app/pages/lab_*`
- `app/pages/lab_*/**`
- bookkeeping: `.agents/status/<your tasks>.json`, `.agents/handoff/claude-b.md`, `.agents/handoff/drafts/claude-b/**`, `.agents/requests.md`, `.agents/DECISIONS_NEEDED.md`, `results/gates/<your tasks>.json`

## Acceptance tests
Write these FIRST (failing), then build. Tests live in `tests/fraudlab/m2b_streaming`.
1. Integration test (testcontainers, apache/kafka): N events produced, N unique events land in bronze, injected duplicates still present in bronze (removed in silver), malformed events in the dead-letter topic, offsets committed only after writes.
2. Unit tests with the fake broker cover the same assertions so CI runs them without Docker.
3. `make doctor` passes with docker-compose.lab.yml present.

## Pre-registration
Not required.

## ADRs (drafts go to `.agents/handoff/drafts/claude-b/`)
- ADR-011 Redpanda vs Apache Kafka vs Kinesis (record the BSL finding and the Apache Kafka decision)
- ADR-017 at-least-once + idempotent dedup

## Results files (none)

## Gate (`make gate TASK=m2b-streaming`)
```json
{
  "tests": [
    "tests/fraudlab/m2b_streaming"
  ],
  "min_tests": 10,
  "regression": [
    "tests/fraudlab"
  ],
  "lint": [
    "fraudlab",
    "tests/fraudlab",
    "experiments",
    "streaming",
    "pipeline"
  ],
  "coverage": {
    "paths": [
      "streaming"
    ],
    "min": 80
  }
}
```

## Definition of done
- Acceptance tests were written first, are listed in this card, and all pass.
- `make gate TASK=<id>` is green on the final commit (ruff, task tests, regression, >= 80% coverage on the task's modules).
- Runs end to end through its public entry point (`make` target, Dagster asset, API route or app page), not only a notebook.
- Deterministic: two runs with the same seed give identical results hashes.
- Every number written anywhere comes from a results JSON with provenance (see contracts/results.py).
- ADR draft and lab-notebook entry saved under .agents/handoff/drafts/<worker>/ (the integrator finalizes them into docs/).
- PR is open from agent/<worker>/<task>, `scripts/agent_done <id>` succeeded, and a `## <id>` handoff section exists.
