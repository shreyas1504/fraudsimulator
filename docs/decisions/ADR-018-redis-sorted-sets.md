# ADR-018: Redis sorted sets for online velocity features, not Feast

- Status: accepted
- Date: 2026-12-15
- Task: m2-features-parity

## Context
The firewall and the card scorer need velocity features (payments per card in 1 hour and 24 hours, distinct devices,
the amount against the card's 30-day median) at decision time, well under 50 ms, and the same values offline for
training. The classic failure is training/serving skew: offline SQL and online code drift apart.

## Options considered
- One definitions module, computed online with Redis sorted sets and offline with DuckDB, checked against each other.
- Feast (or another feature store) with an online store adapter.
- Online computation only, logged for training.

## Decision
- Each feature is defined once in `fraudlab/features/definitions.py`, including the semantics that usually cause skew:
  an open window, ties excluded, point in time as of processing (an event sees only events that arrived before it),
  6 hours of allowed lateness with a drop beyond it, and retention of 30 days plus the lateness.
- Online: one Redis sorted set per card, scored by event time (`ZCOUNT` for counts, `ZRANGEBYSCORE` for devices and
  amounts), trimmed to the retention horizon.
- Offline: one DuckDB query over the event log.
- A brute-force Python reference implements the definitions; hand-built cases and property tests check all three, and
  a full replay of the stream asserts zero mismatches.

## Why not the others
- Feast would add a registry, a materialisation job and an online-store adapter, and its default point-in-time join is
  by event time, which is not what an online store that sees late arrivals actually computed. Four features do not
  justify the platform. It is the production path once features number in the dozens.
- Logging online values for training avoids skew but cannot backfill features for history the online path never saw.

## Evidence
- `fraudlab/features/definitions.py` and `tests/fraudlab/m2_features_parity`.
- The full replay: `results/lab/m2_parity.json#metrics.mismatches` over `results/lab/m2_parity.json#metrics.compared`
  events.

## Consequences
- Exact parity, tested, with the semantics written in code.
- A handful of logarithmic-time Redis commands per event.
- Offline uses a self-join rather than window frames (needed for the arrival-order condition); its cost grows with
  events per card per 30 days, which is fine at simulator, ULB and PaySim sizes.
- The median needs the raw amounts, not only a count; bounded by retention.

## Revisit when
The number of features grows past what one definitions module can hold, or several services need the same features.
