# ADR-007 (draft): random exploration plus IPW to measure fraud when labels come from our own alerts

Status: proposed (claude-b, m5-selection-bias). Evidence: `results/lab/m5_selection_bias.json`.

## Context
A deployed fraud model decides which payments analysts review. Only reviewed payments get a confirmed label;
missed fraud shows up later, and only partly, as chargebacks. So the labelled data both underestimates fraud and
overstates the model's recall, and every refit learns from the model's own blind spots. The lab (M5) and the
firewall (X3 north star) both need fraud rate and catch rate estimates that do not inherit this bias.

## Decision
- Reserve a small **uniform random exploration** arm: each unflagged payment is reviewed with a known probability
  `e` (1% by default). This is in addition to the model's top-k alerts.
- Estimate fraud rate and recall with **inverse-propensity weighting**: Horvitz-Thompson as the primary estimate,
  self-normalised (Hájek) reported alongside it.
- Log the propensity with every review decision. An estimate without a known propensity is not reported as
  unbiased.
- Report the naive estimates (review labels only, and review labels plus chargebacks) next to them, as the
  baseline the bias is measured against.

## Why not the alternatives
- **Naive plus chargebacks.** Biased downward by `(1 - q)` times the missed fraud, and `q` is unknown in practice.
- **Doubly robust (model-based outcome estimate plus IPW correction).** Lower variance when the outcome model is
  good, but it adds a second model to validate. With known, non-extreme propensities, plain IPW is already
  unbiased. Revisit DR if exploration has to drop well below 1%, or if propensities become estimated rather than
  designed.
- **Weight clipping.** Useful when propensities vary. Under uniform exploration the weights take only two values
  (1 and 1/e), so clipping at the 99th percentile changes nothing. M5 reports it to show this.

## Consequences
- Exploration costs reviewer time: about 1% of traffic is reviewed at random, regardless of risk. The variance
  ratio in M5 is the price of the unbiased estimate, and it is disclosed rather than thresholded.
- A small exploration arm finds few frauds per period, so IPW intervals are wide. M5's sensitivity runs over the
  exploration rate show how the width shrinks as `e` grows.
- Selection bias in the training labels is a separate problem: models are still refitted on biased labels.
  Weighting the training loss by 1/propensity is the natural next step and is not covered here.
