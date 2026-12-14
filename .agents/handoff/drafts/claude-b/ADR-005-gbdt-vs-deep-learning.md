# ADR-005 (draft): gradient-boosted trees, not deep learning, for tabular fraud scoring

Status: proposed (claude-b, m3-leaderboard). Evidence: `results/lab/m3_leaderboard.json`.

## Context
The lab's detectors score one payment at a time from a few dozen tabular features: amounts, channel, merchant
category, velocity counts and card-history flags. The models must train in minutes on a laptop at $0 and
reproduce bit for bit from a seed. They must also score inside the firewall's latency budget and feed SHAP memos
(M6). The M3 zoo compares logistic regression, random forest, XGBoost, LightGBM and Isolation Forest behind
`contracts.detector.Detector`, with the same search budget for each.

## Decision
Use gradient-boosted trees (XGBoost or LightGBM, whichever M3 ranks higher on the simulator) as the default
supervised detector. Keep logistic regression as the baseline every claim is compared against. Do not add a deep
tabular model (MLP, TabNet, FT-Transformer) to the zoo for now.

## Reasons
- Published tabular benchmarks (Grinsztajn et al. 2022; Shwartz-Ziv and Armon 2022) find tree ensembles match or
  beat deep models on medium-sized tabular data, at a small fraction of the tuning cost. The pre-registered M3
  hypothesis states this prior; the leaderboard tests it on our three datasets rather than assuming it.
- Trees handle unscaled, skewed and count features and their interactions without feature engineering, and they
  give exact TreeSHAP attributions for the M6 memos.
- With fixed thread counts and seeds, the zoo reproduces bit for bit on CPU (a determinism test covers it). GPU
  deep-learning training is not bit-reproducible by default and would break the results-hash gate.
- Latency: a few hundred shallow trees score one row in well under a millisecond in-process.

## Consequences
- The X6 upgrade adopts the M3 winner only if pre-registered thresholds 2 (boosted beats logistic regression by
  at least 0.02 PR-AUC at Holm p < 0.05) and 3 (mean Kendall's tau of at least 0.70) hold on the simulator. If
  they don't, the simpler model stays.
- Sequence models over a card's history (RNNs, transformers) are out of scope. The velocity and card-history
  features are a hand-built summary of that sequence.
- Revisit this ADR if a dataset arrives with raw sequences or text, or if a deep tabular model beats the winner
  on the same pre-registered protocol.

## Alternatives
MLP or TabNet (more tuning, non-deterministic on GPU, no exact SHAP), a single random forest (usually below
boosting on PR-AUC, larger models), and logistic regression only (transparent, but misses interactions such as
velocity × channel).
