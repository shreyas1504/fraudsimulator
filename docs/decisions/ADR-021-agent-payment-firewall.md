# ADR-021: An agent-payment firewall over the other frontier options

- Status: accepted
- Date: 2026-12-14
- Task: x3-eval

## Context
The project needed one flagship feature on top of the fraud lab. Agents that can pay are new, standards are being
written now, and no incumbent solves "does this payment match what the user authorised, and was the agent
manipulated on the way". The reasoning against the alternatives is in the X-factor section of
[`docs/PLAN.md`](../PLAN.md); this record adds what the evaluation then showed.

## Options considered
- Federated cross-bank learning.
- Graph neural network mule detection.
- Behavioural scam-in-progress detection.
- Private set intersection.
- An agent-payment firewall (layered: cryptographic, policy, intent, behaviour) with a public benchmark.

## Decision
Build the firewall and release AgentPay-Bench. The layers are ordered L1 crypto, L2 policy, L3 intent,
L4 behaviour; rule layers set a floor, model layers give probabilities, and a cost policy picks the action.

## Why not the others
- Federated learning is valuable but banks are already piloting it, and a five-bank simulation is hard to make
  convincing.
- Graph neural networks for mules are well studied and in production at vendors; the fraud-ring graph in the lab
  already covers the core idea.
- Behavioural scam detection needs real device telemetry to be credible and simulation is weak there.
- Private set intersection is impressive cryptography but a narrow demo with little ML or data content.

## Evidence
- The layers are complementary: the full firewall's macro catch rate
  ([`x3_eval.json#metrics.macro_catch_rate.value`](../../results/agentguard/x3_eval.json)) is above each single layer
  (`metrics.ablation.value.L1.macro_catch_rate.value` 0.3157, `...L2...` 0.8029, `...L3...` 0.4924,
  `...L4...` 0.2750) and above L1+L2+L3, with the paired-bootstrap differences in
  `metrics.paired_difference_vs_full`.
- The cryptographic, policy and intent layers carry most of the work: every protocol-level attack type is caught at
  1.0000 (`metrics.per_attack_catch_rate`).
- The behavioural layer is the weak point: hijacked credentials are caught at 0.0080, which is why the macro rate
  misses its pre-registered target (`metrics.preregistered_thresholds_met`: `north_star` and `false_block` false).
- Decision latency is far inside the budget: `metrics.p99_latency_ms`.
- An adaptive attacker keeps evading hijack and split under search even after hardening:
  [`x3_adaptive.json#metrics.evasion_after`](../../results/agentguard/x3_adaptive.json).
- Pre-registration: [`docs/preregistration/x3-eval.md`](../preregistration/x3-eval.md).

## Consequences
- The claim to make is "catches the protocol-level attacks exactly, at sub-millisecond cost", not "solves agent
  fraud": stolen credentials used in scope remain the open problem, and the README says so.
- The benchmark carries a taxonomy (OWASP LLM Top 10, MITRE ATLAS) so other defenses can be compared on the
  same attacks.

## Revisit when
The behavioural layer is upgraded (launch 3) and catches hijacked credentials, or a real agent-payment protocol
ships signed intents widely enough to evaluate on real traffic.
