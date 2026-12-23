# Glossary

Terms used on this site, for readers who don't work in payments or statistics.

**Ablation.** Re-running an evaluation with parts switched off (one layer at a time, say) to see what each part
contributes.

**Agent mandate.** A message the user signs that says what an AI agent may buy, from whom, up to how much and until
when. AgentGuard checks every payment against it.

**Allowed lateness.** How far behind the newest event an event may arrive and still be counted. Later events are dropped
and counted.

**Approve, step-up, decline.** The three decisions. A step-up asks the human to confirm, which costs some friction but
stops most fraud.

**Calibration.** Making a model's scores behave like probabilities: of the payments scored 0.1, about one in ten should
be fraud. Platt scaling fits a logistic curve; isotonic regression fits any increasing step function.

**Chargeback.** A card payment reversed after the cardholder disputes it. Chargebacks are how fraud labels usually
arrive, weeks late.

**Confidence interval (CI).** A range that would contain the true value in 95% of repeated experiments. Here it is
usually from a bootstrap: resampling the test set many times.

**Conformal prediction.** A way to set a threshold with a guarantee, for example "at most 5% of good payments are
flagged", that holds as long as future data looks like the calibration data. It fails visibly under drift.

**Drift and PSI.** Drift is a change in the data a model sees. The population stability index compares the share of
values in each bin with the training data. The usual rule of thumb is that above 0.25 the shift is significant.

**Expected cost.** For each decision, the probability-weighted dollar cost: the fraud loss if approved, the friction and
review cost if stepped up, the lost good customer if declined. The policy picks the cheapest.

**False block.** Declining a good payment or session.

**Friction budget.** The most human confirmations the product may ask for: here 2 per 1,000 benign payments.

**Holm correction.** An adjustment for testing many comparisons at once, so that one lucky "win" is not reported as
real.

**Idempotent.** Doing it twice has the same effect as doing it once. Deduplication makes event processing idempotent.

**Inverse-propensity weighting (IPW).** When labels exist only for payments someone chose to review, weighting each
labelled case by one over its chance of being reviewed recovers an unbiased estimate. That chance is the propensity.

**Leakage.** Information from the test set, or from the future, reaching the model during training. It inflates scores.

**Macro catch rate.** The share of attacks caught, averaged over attack types so that each type counts equally.

**Online and offline features.** Online features are computed per event as it arrives (Redis). Offline features are
computed in batch over history (DuckDB). Parity means they give identical values.

**Pre-registration.** Writing down the hypothesis, metric and pass mark before running the experiment, committed to git
so the timestamp proves the goalposts did not move.

**PR-AUC.** The area under the precision-recall curve. Unlike accuracy, it stays informative when fraud is rare.

**Provenance.** The record of how a number was made: git commit, config hash, data hash, seed.

**Red-team.** Attacking your own system on purpose, here with a search attacker that may only change what a fraudster
plausibly could.

**Selection bias.** Learning only from the cases your own system chose to look at, which makes fraud look rarer, or the
model look better, than it is.

**Volatile metric.** A number that depends on the wall clock (latency, throughput). It changes from run to run and
machine to machine, so it is reported but kept out of the results hash.

**Watermark.** The stream processor's estimate of how far event time has progressed. Events older than the watermark
minus the allowed lateness count as too late.
