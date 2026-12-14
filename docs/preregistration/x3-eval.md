# Pre-registration: x3-eval

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
At a fixed friction budget of at most 2 human confirmations per 1,000 benign agent payments, what fraction of the seven AgentPay-Bench attack types does the full AgentGuard firewall catch, and does the full firewall beat every single layer and every named baseline?

## Hypothesis
The layers are complementary: L1 crypto catches tampering and replay almost perfectly, L2 policy catches scope creep, L3 intent verification catches prompt injection and typosquatting, and L4 behavioral features catch hijacked credentials and runaway retries. The full firewall therefore beats each single layer on the macro-average catch rate. An adaptive attacker with a larger query budget evades more often, and hardening (adding the layer or feature each evasion exploited) reduces evasion at a fixed budget.

## Metrics
- **Caught**: an attack session counts as caught if the firewall declines it, or steps it up and the simulated human rejects it (the simulated human always rejects an attack and approves a benign session). A benign session stepped up is a *confirmation*; a benign session declined is a *false block*.
- **Per-attack catch rate**: caught / total, for each of the 7 attack types in `contracts.events.ATTACK_TYPES`.
- **North star**: the macro-average of the seven per-attack catch rates, at the operating point where benign confirmations are <= 2 per 1,000 benign payments (step-up threshold chosen on the calibration split, below).
- **95% CI**: percentile bootstrap, 1,000 resamples of sessions within each attack type (and of benign sessions for rates on benign), seed 42; the north-star CI resamples each type then macro-averages.
- **False-block rate**: declined benign sessions / benign sessions. **Confirmations per 1,000**: stepped-up benign sessions per 1,000 benign payments, reported with every catch number.
- **p99 latency**: per-decision wall time over the whole evaluation stream, LLM judge excluded (the X2 measurement protocol).
- **Ablation**: the same metrics for each single layer alone (L1, L2, L3, L4), for L1+L2+L3 (no behavioral model), for the full firewall, and for the baselines below.
- **Evasion-vs-budget**: for the search-based adaptive attacker, the fraction of attack goals achieved (a payment that is approved and violates the intent) as a function of query budget B in {10, 50, 250, 1000} firewall queries, per attack type that supports adaptation, before and after hardening.

## Success threshold
All fixed now, evaluated on the held-out evaluation split only:
1. North star: macro-average catch rate >= 0.90 **and** the lower bound of its 95% bootstrap CI >= 0.85, at <= 2 confirmations per 1,000 benign payments (this restates the PRD threshold).
2. False-block rate on benign sessions <= 0.001.
3. p99 decision latency < 50 ms.
4. The full firewall's macro-average catch rate exceeds that of every single layer, with the paired bootstrap difference's 95% CI lower bound > 0 for each comparison.
5. The full firewall's macro-average catch rate exceeds the amount-threshold rule's and approve-all's (approve-all catches 0 by definition).
6. Evasion rate is non-decreasing in query budget, and hardening lowers the evasion rate at B = 1000 by at least 0.10 absolute for every attack type whose pre-hardening evasion rate is above 0.10.
These values are the PRD's pre-registered numbers (1 to 3) or stated priors (4 to 6); none was chosen after seeing a result.

## Data and split
Simulated only, from the X1 simulator and the AgentPay-Bench generator, one master seed (42).
- **Benign**: 20,000 sessions of benign agent payments (varied intents, merchants, amounts, retry behaviour).
- **Attacks**: 1,000 sessions per attack type per split (7,000 per split).
- **Splits**, generated from disjoint seeds and fixed before any layer is evaluated: *development* (50%, used while building the layers and the L4 model), *calibration* (25%, used only to set the step-up threshold that meets the friction budget; never used to fit anything else), *evaluation* (25%, touched once for the reported numbers).
- **Attack-variant hold-out**: each attack type has 5 generator variants (for example different injection phrasings, different split patterns); variants 1 to 3 appear in development and calibration, variants 4 and 5 appear **only** in the evaluation split. Catch rates on held-out variants are reported separately next to the pooled number.
- The attack generator is frozen (git tag `x1-frozen`) before the layers' parameters are tuned, so defenses are not tuned to a moving attacker.

## Method
1. Freeze the generators and splits; commit the benchmark manifest with data hashes.
2. Build and tune L1 to L4 on the development split only.
3. Choose the step-up threshold on the calibration split as the lowest threshold giving <= 2 benign confirmations per 1,000 (with the bootstrap estimate of that rate at or below 2).
4. Evaluate once on the evaluation split: per-attack, per-layer and baseline tables, north star, false blocks, confirmations, latency.
5. Run the adaptive attacker (random search over the attack's parameter space, a deterministic cached-LLM variant optional) at each budget, against the firewall before and after hardening; hardening is done on the development split using only the evasions found there.
6. Write `results/agentguard/x3_eval.json` and `results/agentguard/x3_adaptive.json` with provenance; generate heatmap and curves from those files only.

## Baselines
- Approve-all.
- A single amount-threshold rule (decline above the 99th percentile of benign amounts on the development split).
- Each single layer on its own (L1, L2, L3, L4), and L1+L2+L3 without the behavioral model.
- A random-step-up policy with the same confirmation rate (to show the catch rate is not just step-up volume).

## What would count as a miss
- North star below 0.90, or CI lower bound below 0.85, or the friction budget exceeded: reported as a miss in the README's "What didn't work" section with the measured values; the threshold is not edited.
- Full firewall not better than some single layer (condition 4): reported, with the per-attack table showing where the layers overlap.
- Held-out variants (4 and 5) catch rate more than 0.10 below the development variants (1 to 3) for any attack type: reported as overfitting of the defense to the generator.
- Hardening failing condition 6: reported; not retried against the evaluation split.
- Any use of the evaluation split to choose a parameter invalidates the run; it is discarded and reported, not quietly rerun.

## Limitations
- Simulated sessions against simulated merchants. The numbers support relative comparisons between defenses, not a real-world absolute rate.
- The author wrote both the attacks and the defenses; held-out variants and the adaptive attacker reduce but do not remove this circularity. A third party's attacks are the right external test.
- The simulated human is perfect (always rejects attacks), which overstates the benefit of step-up; a sensitivity run with a human who misses 10% of attacks is reported as exploratory.
- The adaptive attacker is search-based over a bounded parameter space; it is not a proof of robustness against a creative human attacker.
- Latency is in-process on one machine.

## Result
Measured by `experiments/x3_eval.py` and `experiments/x3_adaptive.py` (master seed 42) on the held-out evaluation
split only: `results/agentguard/x3_eval.json` and `results/agentguard/x3_adaptive.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Macro catch >= 0.90 with CI lower bound >= 0.85, at <= 2 confirmations per 1,000 | 0.8583 (95% CI 0.8576 to 0.8591); 2.0083 confirmations per 1,000 | **missed** |
| 2 | False-block rate <= 0.001 | 0.0040 (20 of 5,000 benign sessions) | **missed** |
| 3 | p99 latency < 50 ms | 0.5089 ms | met |
| 4 | Full beats every single layer, paired CI lower bound > 0 | true for every layer (`full_beats_each_layer`) | met |
| 5 | Full beats the amount-threshold rule and approve-all | 0.8583 against 0.0519 and 0.0000 | met |
| 6 | Evasion non-decreasing in budget; hardening lowers evasion at B = 1000 by >= 0.10 for types above 0.10 | non-decreasing: true; hardening gain met for `runaway_retry`, missed for `hijacked_credentials` and `scope_creep_split` | **missed** |

Overall: partly met (latency, ablation and baseline comparisons hold; the north star, the false-block bound and
the hardening condition were missed).

Where the north star fell short: six of the seven attack types are caught at 1.0000, and
`hijacked_credentials` at 0.0080, so the macro average is capped near 0.857. The behavioural layer (L4) does not
separate a thief using the real keys in scope from the user; held-out variants are caught as well as seen ones
(heldout gap within the bound). Scope-creep splits are caught at 1.0000 on the evaluation set but evade in every episode under the
adaptive search, before and after hardening. Confirmations also came in just over the budget (2.0083 against 2). Mean evasion at the largest budget fell from 0.3810 to 0.2857
after hardening. Launch 3 (M6 red-team, X6 upgrades) targets these misses. The friction budget, false-block bound
and north-star rate were not tuned after seeing results.
