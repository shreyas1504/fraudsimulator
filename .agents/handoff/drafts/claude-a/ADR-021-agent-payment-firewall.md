# ADR-021: An agent-payment firewall over the other frontier options (evidence)

- Status: proposed (evidence section drafted by claude-a, X3); reasoning in docs/PLAN.md, X-factor
- Context task: x3-eval

## Evidence (results/agentguard/x3_eval.json, git 0a67846, seed 42)
- Layers are complementary as hypothesised: on the evaluation split the full firewall's macro
  catch rate (0.858) beats each single layer (L1 0.316, L2 0.803, L3 0.492, L4 0.275) and
  L1+L2+L3 (0.846), every paired-bootstrap lower bound above 0; amount threshold 0.052,
  random step-up at the same confirmation rate 0.008.
- Cryptographic and policy layers do most of the work: tampering, replay, injection, typosquat,
  split and runaway retry are all caught at 1.000; the behavioural layer is the weak point
  (hijacked credentials 0.008).
- p99 decision latency about 0.5 ms in-process, far inside the 50 ms bound.
- Misses, reported: north star 0.858 < 0.90; false blocks 0.0040 > 0.001; confirmations 2.008
  vs a budget of 2. Adaptive attacker: hijack and split evade fully before and after hardening
  (x3_adaptive.json).

## Consequence for the decision
The layered, rules-first design is justified by the ablation; the claim to make is "catches
the protocol-level attacks exactly, at sub-millisecond cost", not "solves agent fraud": stolen
credentials used in-scope remain the open problem.
