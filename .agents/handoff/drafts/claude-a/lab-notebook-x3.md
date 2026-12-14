# Lab notebook: X3 evaluation and adaptive attacker

Pre-registration: `docs/preregistration/x3-eval.md`. Constants: `configs/agentguard/eval.yaml`
(committed with the failing tests, before any run). Results: `results/agentguard/x3_eval.json`,
`results/agentguard/x3_adaptive.json`; figures in `results/agentguard/figures/` are drawn from
those files only. Every number below is copied from them.

## What was built
- `agentguard/bench/generate.py`: AgentPay-Bench. Three splits from the frozen X1 simulator,
  each its own seeded world (seed = H(master 42, split)), so no users, keys or sessions are
  shared. Benign and attack sessions are interleaved in a seeded order; each split is one stream
  in event-time order. 10,000 / 5,000 / 5,000 benign sessions and 1,000 sessions per attack
  type per split; variants 4 and 5 only in eval. `--out` writes the release, `--check` compares
  a regeneration with the manifest (`results/agentguard/agentpay_bench_manifest.json`).
- `agentguard/bench/score.py`: the scoring script. Reads a released split plus a decisions file
  (only non-approvals listed) and prints the metrics. Definitions: an attack session is caught
  if one of its *fraudulent* payments is declined or stepped up (the simulated human rejects
  every attack); the victim's own setup payments count neither way; a confirmation is a
  stepped-up benign payment (per 1,000 benign payments); a false block is a benign session with
  a declined payment. Percentile bootstrap, 1,000 resamples, seed 42, sessions resampled within
  attack type; paired differences reuse the same draws. Sessions are sorted by id before
  scoring, so the result does not depend on the order the labels arrive in.
- `agentguard/bench/evaluate.py`: runs, calibration, L4 fit. Calibration records the cost
  policy's inputs (p, amount, rule floor) on one calibration run at threshold 0, sweeps every
  threshold that changes a benign decision offline (vectorised), takes the lowest one within
  2 per 1,000 (point estimate and bootstrap mean), then confirms it with a real run, because
  L4 only learns from approved payments and so the threshold feeds back into state. If the
  confirmation exceeds the budget, the next threshold is tried (up to 6 real runs).
- `agentguard/bench/harden.py`, `agentguard/sim/attacks/adaptive.py`: see below.
- `experiments/x3_eval.py`, `experiments/x3_adaptive.py`; `make product-x3`, `make product-bench`.

## Building on the development split (allowed by Method 2)
- Dev probe (full dev split, fitted L4, threshold calibrated on dev for the probe only): full
  run 18 s for 44.7k payments; macro catch about 0.86, with hijacked credentials at 0.02 and all
  other types at 1.00; benign false-block rate 0.0047. The probe numbers are not results; they
  are why the expectations below were written before the evaluation run.
- Benign declines on dev were 37 cost-policy declines (benign agents that retry close to their
  limit score about 0.88 under L4, and at that p a decline is the cheapest action) and 13 with
  an agent-velocity floor. The pre-registered calibration minimises step-ups only, so these
  stay. I did not redesign L4 features or change the cost constants to move them.
- L4 is fitted only on the payments it scores in the full firewall (L1 failures stop the chain
  before L4), balanced class weights. Balanced weights make p an over-estimate in absolute
  terms; the cost policy reads p as a probability. Recorded as a limitation.
- Dry runs of both experiments used master seed 4242 and small splits (disjoint worlds) so the
  real evaluation split was not touched before the single run.

## Expectations written before the evaluation run
North star likely below 0.90 (hijacked credentials), false-block rate likely above 0.001,
full firewall likely beats every single layer. Hardening: dev-world dry runs at seed 4242
suggested hijacked credentials and scope-creep splits evade at budget 1 and hardening (rules +
L4 refit) helps runaway retry only.

## Result
Pre-registered run at 1e7580c (`results(x3)` 1681d8d); re-run at 0a67846 only to add the
README's required metric names and to fix the adaptive run's data hash (it hashed the bytes of
x3_eval.json, which carry wall-clock latency). Every earlier value was identical on the re-run
(checked field by field; latency aside). Provenance of the committed files: git 0a67846,
config 66496b72..., data 6848635e..., seed 42.

Evaluation split, full firewall (threshold 0.8738 from the calibration split, confirmed 1.818 per
1,000 there):
| metric | value | 95% bootstrap | target | |
|---|---|---|---|---|
| macro catch rate (north star) | 0.8583 | 0.8576-0.8591 | >= 0.90, low >= 0.85 | **miss** |
| confirmations per 1,000 benign payments | 2.008 (13 of 6,473) | 0.93-3.26 | <= 2 | **miss (just over)** |
| false-block rate (benign sessions) | 0.0040 (20 of 5,000) | 0.0024-0.0058 | <= 0.001 | **miss** |
| p99 latency | about 0.5 ms (volatile) | | < 50 ms | met |
| held-out variants (4-5) vs seen (1-3) | 0.857 vs 0.859 | | gap <= 0.10 | met |

Per attack: six types at 1.000; hijacked credentials 0.008 (seen 0.013, held-out 0.000). The
whole north-star miss is that one type.

Ablation (macro catch, eval): full 0.858; L1+L2+L3 0.846; L2 0.803; L3 0.492; L1 0.316;
L4 0.275; amount rule 0.052; random step-up at the same rate 0.008; approve-all 0. The full
firewall beats every single layer with paired-bootstrap lower bounds above 0 (smallest:
L1+L2+L3, +0.012, low 0.0096) and both baselines: conditions 4 and 5 met. Caveat: L2 alone and
L1+L2+L3 could not meet the friction budget at any threshold (agent-velocity step-up floors;
3.2 and 4.0 confirmations per 1,000 on eval), so their catch rates are not at the budget.
Sensitivity (human misses 10% of attacks, exploratory): 0.858, unchanged, because almost every
catch is a decline rather than a step-up.

Adaptive attacker (30 goals per type, fresh adaptive-eval world): mean evasion at B = 1000 was
0.381 before hardening and 0.286 after. Hijacked credentials and scope-creep splits evade in
every goal within 10 queries, before and after. Runaway retry 0.67 -> 0.00 after hardening.
Hardening found 85 dev evasions; no disabled rule fired on half of them (risky_categories 0.24),
so none was enabled; the L4 refit plus re-calibration (threshold 0.885, 1.67 per 1,000 on cal)
removed runaway-retry evasion only. Condition 6: non-decreasing met; hardening gain missed for
hijacked credentials and scope-creep splits.

## What didn't work
- Hijacked credentials: the simulated hijack uses the victim's own signed mandate from a context
  the L4 features barely distinguish; at the friction budget L4 cannot catch it, and the
  adaptive attacker walks through at once.
- Scope-creep splits are caught at 1.000 with generator defaults, but searching the declared
  parameter space finds splits that pass every time: the static number overstates robustness.
- False blocks come mainly from cost-policy declines of benign near-limit retries that L4 scores
  high; the pre-registered calibration controls step-ups, not declines.
Candidates for a new pre-registration (not tried on this eval split): device/agent-binding
features or a step-up rule for first-seen agents on a known key; a cumulative-spend feature per
intent; calibrated (prior-corrected) L4 probabilities before the cost policy.
