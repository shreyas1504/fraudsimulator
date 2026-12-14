# ADR-001: Time-ordered split instead of a random split

- Status: accepted
- Date: 2026-12-14
- Task: m1-leaky-vs-honest

## Context
`legacy/fraud_engine.py` split rows at random (stratified, `Time` dropped). Fraud is a moving target: tactics
change, so a random split lets the model train on rows from the same period, and the same tactics, as the rows
it is scored on. Production scores the future only.

## Options considered
- Random stratified split (the legacy behaviour).
- One forward time-ordered split: first 60% train, next 20% validation, last 20% test.
- Rolling-origin (expanding-window) cross-validation.

## Decision
Every lab experiment evaluates on a time-ordered split on `Time`: train, then validation (thresholds and any
tuning), then test (reported once). No shuffling. The honest pipeline (`fraudlab/eval/honest.py`) is the reference
implementation, and a test asserts that no test row was seen when fitting.

## Why not the others
- Random split leaks future tactics into training and inflates every metric; that is the failure this lab
  exists to show.
- Rolling-origin uses the data better, but a single forward split keeps M1 identical to its pre-registration.
  It is adopted later where runtime allows (M3).

## Evidence
- The time-split step of the leak ablation is in
  [`results/lab/m1_leaky_vs_honest.json#metrics.ablation.value[4]`](../../results/lab/m1_leaky_vs_honest.json),
  and the steps sum to the total inflation (`metrics.ablation_sum_minus_inflation`).
- No test row is in the honest fit: `results/lab/m1_leaky_vs_honest.json#metrics.test_rows_in_honest_fit`.
- Pre-registration: [`docs/preregistration/m1-leaky-vs-honest.md`](../preregistration/m1-leaky-vs-honest.md).
- Caveat: the stand-in data's drift is a modelling assumption (`fraudlab/data/ulb.py`), so the size of this step
  follows from that assumption; the run on the real ULB file (pending decision D-3) is the check.

## Consequences
- Test sets hold fewer frauds, so intervals widen; we report the bootstrap interval instead of hiding it.
- Validation always sits between train and test in time, so thresholds see the nearest past.
- Random-split numbers from other work are not comparable with ours; the leaderboard states the split per row.

## Revisit when
Data from a source with stable, non-drifting fraud patterns is added, or M3 shows rolling-origin changes the
model ranking.
