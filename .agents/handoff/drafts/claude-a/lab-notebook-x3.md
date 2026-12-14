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

## Result (one run)
(filled from the results files after the run)
