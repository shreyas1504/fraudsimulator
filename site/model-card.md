# Model card: the M7 scoring model

Format after "Model Cards for Model Reporting" (Mitchell et al.), shortened. Numbers come from
`results/serving/m7_serving.json` unless another file is named. The weights are in
[`api/model.json`](https://github.com/shreyas1504/fraudsimulator/blob/main/api/model.json), written by
`python -m api.bench --seed 42`.

## Model details

- **What it is.** A standardised logistic regression over six inputs: card payments in the last hour and the last 24
  hours, distinct devices on the card in 24 hours, the amount divided by the card's 30-day median amount, the log of
  the amount, and an e-commerce flag. Version `m7-logistic-dd4e3e7ef4d7`; the version is a hash of the weights.
- **Where it runs.** In the FastAPI `/score` service (`api/app.py`), in pure Python at request time. The first four
  inputs come from the Redis online feature store, whose definitions M2 proved equal to the offline ones.
- **What decides.** The model only gives a fraud probability. Approve, step-up or decline is chosen by M4's
  expected-cost policy with the lab's assumed costs (`configs/lab/costs.yaml`).
- **Training.** The seed-42 card stream from the simulator, split by time: the first 70% of event time trains, the rest
  tests. There are no class weights, so the probabilities stay near the base rate, which the cost policy needs.

## Intended use

- Scoring simulated card payments in the local service, to measure serving latency, check online/offline feature
  parity under load and replay incidents.
- A baseline that is easy to read: one coefficient per input, no hidden interactions.

## Out of scope

- Real payments. It has only seen simulated data, and it has never been checked against real fraud.
- Agent payments. The AgentGuard firewall has its own behavioural layer (L4) and rules; this model scores card events.
- Being the strongest model in the lab. On M3's leaderboard XGBoost ranks first on the simulator, with PR-AUC 0.8891
  against 0.7493 for logistic regression (`results/lab/m3_leaderboard.json`). The service uses a logistic model because
  it needs no extra runtime and is easy to audit. Serving the boosted model is future work.

## Metrics and evaluation data

The test period has 42,028 card events with 365 frauds.

| Metric (test period) | Value |
| --- | --- |
| ROC-AUC | 0.9237 |
| PR-AUC | 0.5694 |
| Mean predicted probability | 0.0108 |

The serving benchmark replays every 20th card (371 cards, 6,631 requests) through `/score`. Online features
matched the offline definitions on every request (0 mismatches). In the test-period part of that replay, the policy
approved 10 frauds, stepped up 3 and declined 11, and it stepped up 127 good payments while approving 1,871.

Latency is measured and published on the [results page](results.md) as a volatile metric: it depends on the machine, so
it is not quoted here.

## Factors and known biases

- **The amount carries a lot of weight.** It enters twice as a model input (the log amount and the ratio to the card's
  median) and again in the cost policy. A unit error upstream therefore moves every decision the same way; the
  [incident postmortem](postmortem-unit-change.md) measures exactly that.
- **New cards look average.** A card with no 30-day history gets a neutral amount ratio of 1, so a first payment that is
  unusually large for its owner is not flagged by that input.
- **Simulator biases carry over.** Labels are perfect and immediate, and attack mechanics are stylised (see the
  [datasheet](datasheet.md)). Real labels arrive late and are selected by earlier decisions; M5 measures how much that
  biases naive estimates.
- **One seed, one split.** No confidence intervals are reported for the serving model's test metrics.

## Ethical considerations

A false decline stops a real person from paying, and the costs used here are assumptions, not measured harms. Any use
on real data would need its own evaluation, a fairness review across customer groups (the simulator has none), and
human review of declines.
