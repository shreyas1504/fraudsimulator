# Lab notebook: M5 selection bias from the review feedback loop

Task `m5-selection-bias` (claude-b). Pre-registration: `docs/preregistration/m5-selection-bias.md`.
Every number below comes from `results/lab/m5_selection_bias.json` (master seed 42; simulator seeds 1000 to
1199; reproduce with `make lab-m5`, about 5 minutes on 4 worker processes).

## Setup
- **Data.** Each of the 200 repetitions is a fresh run of the default lab simulator: 14 days, about 142k events.
  The events are cut into 11 equal time blocks. The legacy model (logistic regression on the M3 simulator
  features) is trained on block 0 with full labels. The 10 later blocks are the rounds, on average 128,651 events
  and 1,386 frauds (true fraud rate 1.08%).
- **Each round.** The top 1% of events by score are reviewed (propensity 1). Each unflagged event is reviewed with
  probability e = 1% (propensity known). Each unreviewed fraud becomes a chargeback with probability q = 0.30,
  visible from the next round. The model is refitted on all history, with every unconfirmed event labelled
  legitimate.
- **Estimators** see only review labels, propensities and chargebacks. Construction refuses a label on an
  unreviewed event, and a test checks this.

## Results at the default settings (q = 0.30, e = 0.01); 95% CIs across repetitions in brackets

| target | estimator | relative bias | CI coverage | variance ratio vs naive |
|---|---|---|---|---|
| fraud rate | naive | -0.386 [-0.389, -0.382] | 0.000 | 1 |
| fraud rate | naive + chargebacks | -0.270 [-0.273, -0.267] | 0.000 | 1.03 [0.92, 1.14] |
| fraud rate | IPW | -0.013 [-0.036, +0.011] | 0.885 | 37.8 [29.1, 48.8] |
| fraud rate | IPW clipped | -0.013 [-0.037, +0.010] | 0.885 | 37.8 [29.4, 49.1] |
| fraud rate | IPW self-normalised | -0.013 [-0.038, +0.013] | 0.880 | 37.5 [28.9, 48.8] |
| recall | naive | +0.630 [+0.621, +0.639] | 0.000 | 1 |
| recall | naive + chargebacks | +0.371 [+0.366, +0.376] | 0.000 | 32.7 [24.8, 42.1] |
| recall | IPW | +0.045 [+0.018, +0.070] | 0.885 | 1,615 [1,468, 1,782] |
| recall | IPW self-normalised | +0.045 [+0.021, +0.070] | 0.885 | 1,598 [1,439, 1,795] |

The true recall of the flagging model is 0.611 on average.

## Pre-registered criteria
1. Naive fraud-rate bias below -0.20: **pass** (-0.386).
2. Unclipped IPW: |bias| ≤ 0.05 **and** coverage ≥ 0.90. **Miss.** The bias part holds for both targets
   (fraud rate 0.013, recall 0.045), but coverage is 0.885 for both, just under 0.90.
3. Variance ratios reported with CIs: **done** (table above).
4. Clipped and self-normalised IPW reported next to IPW: **done**.

### Why criterion 2 missed (the pre-registration asks for the cause)
- **Too few explored frauds.** 1% exploration reviews about 1,274 unflagged events per repetition, which turns
  up only **5.2 frauds on average**. One repetition (of 200) found none. The IPW estimate of the unflagged part
  is about 100 × that count, so its sampling distribution is a skewed, Poisson-like count scaled up. A
  percentile bootstrap interval built from about 5 events undercovers, and with zero explored frauds the
  interval collapses to a single value.
- **The sensitivity runs agree.** At e = 0.02 (10.6 explored frauds on average, no repetition with zero),
  coverage is **0.950** for fraud rate and 0.940 for recall, with bias -0.005 and +0.018. At e = 0.005 (2.5
  explored frauds, 16 repetitions with zero), coverage is 0.915, but bias grows to -0.026 for fraud rate and
  +0.084 for recall. The +0.084 recall bias exceeds 0.05.
- **Bias, not just noise, in the recall estimate.** IPW recall is a ratio (known flagged frauds ÷ estimated total
  frauds). Its bias is positive (+0.045, CI excluding 0 at e = 0.01) and shrinks as exploration grows, the
  usual small-sample bias of a ratio estimator.

**The practical reading:** exploration removes the bias, but how much exploration is needed depends on how
many frauds it actually finds, not on its percentage. About 10 explored frauds per evaluation period is the
level at which intervals reached nominal coverage here.

## Sensitivity (coverage of unclipped IPW, fraud rate / recall)
| setting | explored frauds (mean) | naive + chargebacks bias (fraud rate) | IPW bias (fraud rate) | coverage |
|---|---|---|---|---|
| q = 0.10 | 5.3 | -0.351 | -0.016 | 0.915 / 0.920 |
| q = 0.30 (default) | 5.2 | -0.270 | -0.013 | 0.885 / 0.885 |
| q = 0.60 | 5.4 | -0.153 | +0.002 | 0.930 / 0.920 |
| e = 0.005 | 2.5 | -0.271 | -0.026 | 0.915 / 0.915 |
| e = 0.02 | 10.6 | -0.267 | -0.005 | 0.950 / 0.940 |

The naive-plus-chargebacks bias moves with q, as expected: it misses (1 - q) of unflagged fraud. IPW does not
depend on q, because it never uses chargebacks. Coverage across the three q settings (0.885 to 0.930) is
sampling variation at about 5 explored frauds.

## Notes
- **Clipping does nothing here.** Under uniform exploration the weights take two values (1 and 100), and the
  99th percentile is 100. So `ipw_clipped` equals `ipw` except for the bootstrap draw. This is reported, not
  hidden.
- **Recall variance ratios are huge** (about 1,600) because naive recall barely varies: it is almost all flagged
  frauds divided by flagged frauds. The ratio is correct but says more about the naive estimator than about IPW.
- **Worker count.** The number of worker processes is left out of the config hash: it only changes how fast the
  run goes, and a test shows that 1 and 2 workers give the same results hash.
- **Runtime:** 312 s wall clock on 4 workers.
