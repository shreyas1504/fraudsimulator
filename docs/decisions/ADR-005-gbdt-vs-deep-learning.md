# ADR-005: gradient-boosted trees, not deep learning, for tabular fraud scoring

- Status: accepted
- Date: 2026-12-16
- Task: m3-leaderboard

## Context
The lab's detectors score one payment at a time from a few dozen tabular features (amounts, channel, merchant category,
velocity counts, card-history flags). Models must train in minutes on a laptop with free tools, reproduce bit for bit
from a seed, score inside the firewall's latency budget and feed exact attributions to the memos (M6). The M3 zoo
compares logistic regression, random forest, XGBoost, LightGBM and Isolation Forest behind `contracts.detector.Detector`
with the same search budget each.

## Options considered
- Gradient-boosted trees (XGBoost or LightGBM, whichever M3 ranks higher).
- A deep tabular model (MLP, TabNet, FT-Transformer).
- A single random forest.
- Logistic regression only.

## Decision
Use gradient-boosted trees as the default supervised detector, keep logistic regression as the baseline every claim is
compared against, and do not add a deep tabular model to the zoo for now.

## Why not the others
- Deep tabular models: published benchmarks (Grinsztajn et al. 2022; Shwartz-Ziv and Armon 2022) find tree ensembles
  match or beat them on medium-sized tabular data at a fraction of the tuning cost; GPU training is not bit-reproducible
  by default, which would break the results-hash gate; and they have no exact SHAP.
- Random forest: below boosting on PR-AUC on the simulator and larger models.
- Logistic regression only: transparent, but misses interactions such as velocity by channel.

## Evidence
- Simulator leaderboard (`results/lab/m3_leaderboard.json`): XGBoost first
  (`results/lab/m3_leaderboard.json#metrics.simulator_winner`), boosted trees beat logistic regression by more than the
  pre-registered margin at Holm p below 0.05, and the ranking is stable
  (`results/lab/m3_leaderboard.json#metrics.simulator_rank_stability_mean_tau`).
- Real data (`results/lab/m3_leaderboard_real.json`): on PaySim LightGBM beats logistic regression and random forest
  ranks first (`results/lab/m3_leaderboard_real.json#metrics.paysim_winner`); on ULB boosting's gap over logistic
  regression is not significant after Holm correction, a stated miss in `docs/preregistration/m3-leaderboard.md`.

## Consequences
X6 adopts the M3 winner only where pre-registered thresholds 2 and 3 hold on the simulator; where they don't, the
simpler model stays. Sequence models over a card's history are out of scope; the velocity and history features are a
hand-built summary of that sequence.

## Revisit when
Revisit if a dataset arrives with raw sequences or text, or if a deep tabular model beats the winner on the same
pre-registered protocol.
