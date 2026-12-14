# ADR-018 (draft): Redis sorted sets for online velocity features, not Feast

Status: proposed (draft by claude-b for the integrator to finalize into docs/decisions/)
Task: m2-features-parity

## Context
The firewall and the card scorer need velocity features (payments per card in 1 h / 24 h, distinct devices,
amount vs the card's 30-day median) at decision time in well under 50 ms, and the same values offline for
training. The classic failure is training/serving skew: offline SQL and online code drift apart.

## Decision
- Define each feature once (`fraudlab/features/definitions.py`), including the semantics that usually cause
  skew: open window `(t - W, t)`, ties excluded, point-in-time as of processing (an event sees only events
  that arrived before it), allowed lateness 6 h with drop beyond it, retention = 30 d + lateness.
- Online: one Redis sorted set per card scored by event time (ZCOUNT for counts, ZRANGEBYSCORE for devices and
  amounts, ZADD, trim to retention); watermark stored in Redis. Free servers: `redis:<=7.2` or valkey.
- Offline: one DuckDB query over the event log (inequality self-join within 30 d, FILTERed aggregates for the
  shorter windows, running-watermark window for lateness).
- A brute-force Python reference implements the definitions; hand-built cases and Hypothesis properties check
  all three, and a full-stream replay asserts 0 mismatches (`results/lab/m2_parity.json`).

## Why not Feast
Feast would add a registry, a materialisation job and an online-store adapter, and its default
point-in-time join is event-time based, which is not what an online store that sees late arrivals actually
computed. Four features do not justify the platform; the parity test is the part that matters and we keep it.
Revisit if the feature count grows past what one definitions module can hold.

## Consequences
- + Exact parity, tested; semantics documented in code.
- + Fast: a handful of O(log n) commands per event.
- - Offline uses a self-join rather than RANGE window frames (needed for the arrival-order condition); it
  scales with events per card per 30 days, which is fine for the simulator and ULB/PaySim sizes.
- - Median needs the raw amounts (ZRANGEBYSCORE), not just a count; bounded by retention.
