# ADR-010: a heapq discrete-event simulation instead of SimPy

- Status: accepted
- Date: 2026-12-16
- Task: m5-queue

## Context
M5 needs an analyst-queue simulator: N identical analysts, exponential review times, a 24-hour deadline per alert and
three orderings (FIFO, fraud probability, expected dollar loss) replayed on identical arrivals for 100 seeds at several
utilisation levels, plus a staffing curve. Runs must be bit-for-bit deterministic for a fixed seed and cheap enough for
the gate to run twice.

## Options considered
- SimPy (process-based discrete-event simulation).
- Closed-form Erlang-C only.
- A small engine on Python's `heapq`.

## Decision
Write the simulator directly on `heapq` (`fraudlab/queue/des.py`): one heap of analyst free-times and one priority heap
of waiting alerts keyed by the policy. Expired alerts are dropped when an analyst would pick them; "late" means the
review started before the deadline but finished after it.

## Why not the others
- SimPy: readable for richer models (breaks, shifts, skill routing), but for this model it adds a dependency and
  generator overhead, and per-event callbacks make exact replay of the same arrivals across policies more awkward.
- Erlang-C only: no deadlines, no priority orderings, no dollars caught. It is used as the validity reference.

## Evidence
- `results/lab/m5_queue.json`: the engine passes the amended validity check against Erlang-C at all three utilisations
  (`results/lab/m5_queue.json#metrics.validity`), under amendment A1 of `docs/preregistration/m5-queue.md` (decision
  D-10).
- Deadline accounting is a property test: `tests/fraudlab/m5_queue/test_des.py`.

## Consequences
No new dependency, and the full experiment runs in well under a minute on a few workers. The engine is code we own and
must test: hand-checked Erlang-C values, a long M/M/2 run, per-policy ordering, deadline accounting and a property test
that a late review never counts as caught. Validation against Erlang-C is statistical; the registered single-run check
was too noisy to separate a correct engine from a biased one, which amendment A1 fixed.

## Revisit when
Revisit if analysts get shifts, breaks or skill-based routing, where SimPy's process model would pay for itself.
