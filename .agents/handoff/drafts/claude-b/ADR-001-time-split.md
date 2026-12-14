# ADR-001 (draft): time-ordered split instead of a random split

Status: proposed (draft by claude-b for the integrator to finalize into docs/decisions/)
Task: m1-leaky-vs-honest

## Context
`legacy/fraud_engine.py` split rows at random (stratified 70/30, `Time` dropped). Fraud is a
moving target: tactics change, so a random split lets the model train on rows from the same
period, and the same tactics, as the rows it is scored on. Production scores the future only.

## Decision
Every lab experiment evaluates on a time-ordered split on `Time`: first 60% train, next 20%
validation (thresholds and any tuning), last 20% test (reported once). No shuffling. The
honest pipeline (`fraudlab/eval/honest.py`) is the reference implementation; a test asserts the
row-ID intersection of fit data and test data is empty.

## Evidence
M1 ablation step 5 (`time_ordered_split`) in `results/lab/m1_leaky_vs_honest.json`
(`metrics.ablation.value[4].delta`): on the ULB-shaped stand-in this step removes the second
largest share of the inflation. Caveat: the stand-in's drift is a modelling assumption
(`fraudlab/data/ulb.py`), so the size of this delta follows from that assumption; the ULB run
(`--data ulb`, pending D-3) is the real-data check.

## Consequences
- Test sets are smaller in fraud count (the last 20% of ULB is under a day), so CIs widen; we
  report the bootstrap CI rather than hide it.
- Validation is always "between" train and test in time, so thresholds see the nearest past.
- Random-split numbers from other work are not comparable with ours; the leaderboard (M3)
  states the split for every row.

## Alternatives considered
- Random stratified split (legacy): rejected, leaks future tactics.
- Rolling-origin / expanding-window CV: better use of data, adopted later where runtime allows
  (M3); a single forward split keeps M1 identical to the pre-registration.
