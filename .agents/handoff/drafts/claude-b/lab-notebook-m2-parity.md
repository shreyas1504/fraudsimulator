# Lab notebook entry (draft for docs/lab-notebook.md): M2 feature parity, 2026-12-14

Source of numbers: `results/lab/m2_parity.json` (seed 42, data_kind=simulated).

- Pinned semantics first, as code: a brute-force reference (`reference_features`) plus 7 hand-built arrival
  sequences (boundary, ties, late, too late, median, devices, other cards / 30-day edge), then made DuckDB and
  Redis match it.
- Full replay: the simulator stream with injected late (within 6 h) and too-late arrivals; the JSON has the
  event, compared, too-late and mismatch counts (mismatches are zero, and too-late drops agree on both sides).
- Dead end 1: my first Hypothesis property shuffled every group of equal timestamps across the whole stream.
  It failed on `[e0@10, e1@0 (late), e2@10]`: swapping e0 and e2 moves an event past a late arrival, which
  changes what it saw. That is the pinned point-in-time semantics working, not a bug. Restated the property as
  "permuting a contiguous run of equal timestamps changes nothing", checked on the raw arrival stream and on a
  time-sorted copy.
- Dead end 2: a planted "inclusive window edge" bug would almost never show on millisecond timestamps, so the
  "parity test has teeth" check plants a realistic bug instead (accepting too-late events). The window edge is
  covered by the hand-built boundary case on all three implementations.
- Choice: offline uses an inequality self-join, not RANGE window frames, because the arrival-order condition
  (`f.seq < e.seq`) cannot be expressed as a frame over event time.
