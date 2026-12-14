# ADR-010: heapq discrete-event simulation instead of SimPy (draft, claude-b)

Status: proposed (draft for cursor's ADR pass)
Task: m5-queue

## Context
M5 needs an analyst-queue simulator: N identical analysts, exponential review times, a 24 h
deadline per alert, and three orderings (FIFO, fraud probability, expected $ loss) replayed on
identical arrivals for 100 seeds x 5 utilisation levels plus an 8-point staffing curve. Runs must
be bit-for-bit deterministic for a fixed seed and cheap enough for the gate to run twice.

## Decision
Write the simulator directly on Python's `heapq` (`fraudlab/queue/des.py`): one heap of analyst
free-times and one priority heap of waiting alerts keyed by the policy. Expired alerts are dropped
when an analyst would pick them; "late" means review started before the deadline but finished after.

## Alternatives
- **SimPy**: process-based, readable for richer models (breaks, shifts, skill routing). For this
  model it adds a dependency and generator overhead, and per-event callbacks make exact replay of
  the same arrival stream across policies more awkward. Revisit if analysts get shifts or skills.
- **Closed-form Erlang-C only**: no deadlines, no priority orderings, no $ caught. Used only as
  the validity reference.

## Consequences
- No new dependency; the full experiment (100 seeds, 3 policies) runs in about 45 s on 4 workers.
- The engine is ~150 lines we own and must test: hand-checked Erlang-C values, an M/M/2 engine test
  at 1M arrivals, per-policy ordering, deadline accounting, and a Hypothesis property test that a
  late review never counts as caught.
- Validation against Erlang-C is statistical. At c=10 with 100,000 arrivals the sampling noise
  is about the same size as the pre-registered 5% tolerance (see the m5-queue lab notebook and D-10).
