# AgentGuard: a fraud firewall for AI-agent payments, and the lab behind it

AI agents are starting to pay for things on people's behalf. That opens attacks that card fraud models were never built
for: a prompt injection that changes what the agent buys, a tampered or replayed payment mandate, a look-alike merchant,
an agent stuck retrying, purchases split to slip under a limit, a hijacked agent key. AgentGuard is an open-source
firewall that sits between an agent and the payment, decides approve, step-up (ask the human) or decline, and explains
every decision. Behind it is a fraud lab that tests each modelling choice before the firewall adopts it.

Everything here runs on a laptop for free, on simulated data (plus two public datasets for the lab), and every number on
this site is read from a results file in the repository with its provenance: git SHA, config hash, data hash and seed.
The [results page](results.md) is generated from those files when the site is built. Each experiment's success criteria
were committed as a pre-registration before it ran, and misses are reported as misses.

!!! note "Simulated data"
    No real payments, customers or agents are involved. The numbers support comparisons between methods on the same
    data. They are not estimates of real-world fraud rates.

## What was built

**The firewall** checks each agent payment in four layers. L1 verifies the signed mandate (Ed25519). L2 applies rules
such as retry and velocity limits. L3 is an intent verifier that compares the cart with what the user asked for. L4 is
a behavioural model whose score feeds an expected-cost policy. Every decision is written to a hash-chained log with a
reason trace.

**AgentPay-Bench** is the frozen benchmark of simulated agent sessions: seven attack types with five variants each,
where variants 4 and 5 appear only in the evaluation split. The **Agent Checkout Arena** is the app page where anyone
can run the real firewall in the browser.

**The lab** is seven milestones on card data:

- M1, leaky vs honest evaluation;
- M2, a card simulator with online and offline features proven equal;
- M2b, a streaming pipeline with dbt, Pandera and Dagster;
- M3, a cross-dataset leaderboard;
- M4, calibrated three-way decisions and conformal alert budgets;
- M5, selection bias and an analyst-queue simulator;
- M6, red-teaming and grounded memos;
- M7, a FastAPI scoring service on Redis features and the app.

## Results that held

- **Mandate and log integrity.** Every validly signed mandate was accepted and every mutated one rejected
  (1.0000 on 10,000 each). The hash-chained log detected every tampering attempt (1.0000 on 1,000), and a plain log
  detected none (0.0000). Source: `results/agentguard/x2_latency.json`.
- **Leaky evaluation is a large error, and we can measure how large.** The same model scores PR-AUC 1.0000 with the
  leaky protocol and 0.2916 with an honest time-ordered split on the simulator. On the public ULB data it scores
  0.7438 honestly. Source: `results/lab/m1_leaky_vs_honest.json`, `results/lab/m1_leaky_vs_honest_ulb.json`.
- **The online feature store matches the offline definitions exactly.** There were 0 mismatches over 140,094 events,
  with late and out-of-order arrivals included (`results/lab/m2_parity.json`). The served model sees the same numbers:
  0 mismatches over 6,631 requests through `/score` (`results/serving/m7_serving.json`).
- **Amount-aware three-way decisions save money.** On the simulator, approve, step-up or decline by expected cost costs
  1872.55 USD per 10,000 payments, against 6305.89 for the best single threshold and 13627.06 for approving everything
  (`results/lab/m4_decision.json`).
- **Boosted trees win on the simulator.** XGBoost reaches PR-AUC 0.8891 (95% CI 0.8572 to 0.9187), against 0.7493 for
  logistic regression (`results/lab/m3_leaderboard.json`).
- **Conformal thresholds hold their stated false-alert budget.** The rate is 0.0499 at alpha 0.05 over 1,000 splits.
  They also break visibly under drift: 0.4441 after a two-standard-deviation shift (`results/lab/m4_conformal.json`).
- **Grounded memos.** The rule verifier caught every planted false claim (1.0000 of 300) and wrongly flagged none of
  1,000 grounded memos (0.0000) (`results/lab/m6_memos.json`).
- **The lab's upgrades improve the firewall's catch rate.** On a fresh split the upgrades lift the macro catch rate from
  0.8600 to 0.8803, a paired difference of 0.0203 (95% CI 0.0169 to 0.0240)
  (`results/agentguard/x6b_upgrades_e3.json`).

## Results that missed

- **The north star.** The pre-registered target was a macro catch rate of at least 0.90 at no more than 2 human
  confirmations per 1,000 benign payments. Launch 1 measured 0.8583 (95% CI 0.8576 to 0.8591) at 2.0083 confirmations.
  The false-block rate was 0.0040 against a bound of 0.001 (`results/agentguard/x3_eval.json`).
- **The intent verifier's false alarms.** It caught every planted mismatch (1.0000 of 500), but flagged 0.0922 of benign
  carts against a bound of 0.01. The pre-registered v2 lowered that to 0.0280, still a miss
  (`results/agentguard/x2_latency.json`, `results/agentguard/x2b_intent_v2.json`).
- **The upgrades stay off.** With them on, total confirmations are 4.5620 per 1,000 benign payments, over the PRD's limit
  of 2, so by the pre-registered rule `enable_upgrades_by_default` is false (`results/agentguard/x6b_upgrades_e3.json`).
- **Selection bias is fixed in the point estimate, not the interval.** Inverse-propensity weighting removes the naive
  estimate's bias, but its intervals cover the truth in 88.5% of repetitions, short of the pre-registered coverage. The
  naive intervals cover it in 0% (`results/lab/m5_selection_bias.json`).
- **Red-team.** A constrained attacker evades the M3 winner on 0.2397 of frauds at the largest query budget, and
  adversarial retraining lowers that by only 0.0337, with a CI that includes zero (`results/lab/m6_redteam.json`).

The full list, with every missed key, is in the launch notes in `docs/launch/`.

## Where to go next

- [Incident postmortem](postmortem-unit-change.md): a simulated upstream unit change, replayed through the scoring
  service, with detection, dollar impact, fix and prevention.
- [Model card](model-card.md) and [simulator datasheet](datasheet.md): what each is for, what it is not, and the known
  biases.
- [Threat model](threat-model.md): who attacks, how, and which experiment covers each threat.
- [Lab notebook](lab-notebook.md): dated entries, dead ends included.
- [Glossary](glossary.md) and [how to reproduce everything](reproduce.md).
- Decision records: [docs/decisions](https://github.com/shreyas1504/fraudsimulator/tree/main/docs/decisions).
  Pre-registrations: [docs/preregistration](https://github.com/shreyas1504/fraudsimulator/tree/main/docs/preregistration).
