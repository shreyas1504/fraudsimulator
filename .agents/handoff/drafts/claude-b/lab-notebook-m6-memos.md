# Lab notebook: m6-memos (grounded memos and the rule verifier)

All numbers are from `results/lab/m6_memos.json` (seed 42, config hash `6c54c25a...`, clean git
tree; provenance records the SHA and the data hash of the frozen sets).

## What ran, in order
1. `experiments/m06_memo_sets.py --seed 42` built facts packets for the 835 test-period alerts
   (top 2% of the M3 winner's scores; XGBoost; exact TreeSHAP top 5) and froze three sets in
   `results/lab/m6_memos/`: 300 planted (seed 42), 1,000 grounded (seed 43), 1,000 embellished
   (seed 44, 30% embellishment). Committed at `dff5e7b`, before the verifier existed; the
   experiment refuses sets whose SHA-256 differs from the manifest. 835 alerts < 1,000 memos, so
   grounded and embellished sets reuse packets in different random styles.
2. The verifier was written from its grammar and checked on hand-made cases, then run once on the
   frozen sets. No changes after that run.

## Results (Wilson 95% intervals)
| measure | rule verifier | exact string | no verifier |
|---|---|---|---|
| planted claims caught (n = 300) | 1.000 [0.987, 1.000] | 1.000 | 0.000 |
| grounded memos falsely flagged (n = 1,000) | 0.000 [0.000, 0.004] | 0.995 | 0.000 |
| ungrounded memos after the verifier (n = 1,000) | 0.000 [0.000, 0.004] | 0.000 | 0.311 |

Each planted category (wrong number, wrong feature name, wrong direction, feature not in the
packet, wrong transaction id; 60 each) was caught 60/60. The embellishing writer's ungrounded rate
was 0.311 [0.283, 0.340] before the verifier (94 unverifiable-context sentences, 104 fabricated
factors, 113 inflated scores). Criterion 4: the default path used the template with sockets
disabled (in the run and in a test).

All four pre-registered criteria pass.

## Surprises / caveats
- The exact-string baseline is a perfect catcher and a useless filter: it rejects 99.5% of grounded
  memos because they are paraphrased. The rule verifier's value is accepting paraphrase while
  keeping every number and feature checkable.
- These numbers are about the writers we built; a real LLM would phrase claims outside the grammar
  and be flagged (falling back to the template). That is the intended failure mode, but it is
  untested against real model output (limitation in the results file).
