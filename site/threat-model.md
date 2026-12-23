# Threat model

Who attacks the system, how, and which experiment measures each defence. Every rate below is read from the named
results file. "Caught" means stepped up to the human or declined.

## Assets and trust boundaries

- **The user's money and intent.** The user signs a mandate that says what the agent may buy, from whom and up to how
  much. The agent acts under that mandate.
- **The decision log.** It is the audit record of what the firewall decided and why.
- **The detectors and their inputs.** These are the models, the online feature store and the upstream event feed.

The firewall trusts the user's signing key and its own code. It does not trust the agent, the merchant, the network or
the content the agent reads.

## Attacks on agent payments (AgentGuard)

Catch rates are for the full firewall on the X3 evaluation split at the friction budget, 1,000 sessions per attack
type (`results/agentguard/x3_eval.json`, `per_attack_catch_rate`). The layer column comes from the same file's
ablation (`ablation`): it lists the layers that catch every session of that attack on their own.

| Attacker and attack | What it does | Layers that catch it alone | Caught |
| --- | --- | --- | --- |
| Malicious web content: prompt injection | Derails the agent into buying something the user did not ask for | L3 intent verifier | 1.0000 |
| Network or merchant: mandate tampering | Alters the signed mandate's amount, merchant or scope | L1 signature check | 1.0000 |
| Network: replay | Re-sends a valid signed payment | L1 | 1.0000 |
| Look-alike merchant: typosquat | Gets the agent to pay a merchant whose name imitates the intended one | L2 rules; L3 | 1.0000 |
| Buggy or looping agent: runaway retry | Retries a payment again and again | L2 rules; L4 behaviour | 1.0000 |
| Patient attacker: scope-creep split | Splits a purchase into pieces that each stay under a limit | L2 rules | 1.0000 |
| Thief with the agent's key: hijacked credentials | Uses the victim's own valid mandate from a new context | none; the best single layer, L4, catches 0.0170 | 0.0080 |

The static numbers overstate robustness in two places. They come from the adaptive attacker in
`results/agentguard/x3_adaptive.json`, which searches the declared attack parameters with a query budget:

- **Hijacked credentials are the open gap.** L4 cannot separate them at the friction budget, and the adaptive attacker
  evades at every budget.
- **Scope-creep splits that pass every time exist.** The search finds them even though the generator's defaults are all
  caught.

Hardening lowers the overall evasion rate at the largest budget from 0.3810 to 0.2857. The candidate fixes
(device-binding features, a step-up rule for first-seen agents, cumulative spend per intent) need their own
pre-registration and have not been tried on the evaluation split.

**Insider tampering with the log.** Someone with write access edits past decisions. The hash-chained log detected every
tampering attempt (1.0000 of 1,000), and a plain log detected none (0.0000) (`results/agentguard/x2_latency.json`).

## Attacks on card payments (the lab)

| Attacker | Attack | Covered by |
| --- | --- | --- |
| Card thief | Card testing, then cash-out | M2 simulator scenarios; M3 leaderboard |
| Account taker | New device, foreign country, high-value purchases | M2 simulator; M3 leaderboard |
| Fraud ring | Many cards through a few shared devices | M2 simulator; device-count feature (M2) |
| Colluding merchant | Mule bust-out and refund abuse | M2 simulator |
| Adaptive fraudster | Changes amount, timing and splits to evade the model, within a budget | M6 red-team |

In the M6 red-team, the constrained attacker evades the M3 winner on 0.2397 of frauds at the largest budget. Adversarial
retraining lowers that by 0.0337, with a 95% CI that includes zero, and costs clean PR-AUC
(`results/lab/m6_redteam.json`).

## Attacks and failures in the data path

| Threat | Defence | Evidence |
| --- | --- | --- |
| Duplicate deliveries | Idempotent deduplication downstream (ADR-017) | 1.0000 of 10,171 injected duplicates removed (`results/lab/m2b_pipeline.json`) |
| Late events | Watermarks with allowed lateness | 1.0000 of 3,977 late events recovered (`results/lab/m2b_pipeline.json`) |
| Malformed events | Contract checks and a quarantine | 1.0000 of 193 malformed events quarantined, with 0 valid records quarantined (`results/lab/m2b_pipeline.json`) |
| An upstream unit change that passes the schema | Input drift monitor on the amount | [Incident postmortem](postmortem-unit-change.md) (`results/serving/m7_incident.json`) |
| A memo writer that makes up facts | Grounded facts packet and rule verifier (ADR-009) | 1.0000 of 300 planted false claims caught (`results/lab/m6_memos.json`) |

## Out of scope

- Compromise of the user's signing key on their own device.
- Attacks on the hosting platform, and denial of service.
- Real payment networks. The service is local, and all data is simulated or public.
