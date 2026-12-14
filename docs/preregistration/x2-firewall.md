# Pre-registration: x2-firewall

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
Does the layered firewall (L1 crypto, L2 policy, L3 intent verifier, L4 behavioral model, plus the cost policy) meet its correctness and latency bars, independent of how well it catches attacks (that is X3)?

## Hypothesis
The deterministic layers are exact: L1 rejects every tampered, replayed or expired mandate and accepts every valid one; the hash-chained log detects every edit, deletion or reorder; the rules-first intent verifier catches every planted mismatch in a fixed test set while rarely flagging benign carts; and the whole decision path fits in the latency budget without any LLM call.

## Metrics
- **L1 exactness**: over N randomly mutated mandates (one field changed at a time: any signed field, the signature, the nonce, `expires_at`, the cart hash) the fraction rejected; over N untouched valid mandates the fraction accepted. N = 10,000 each (Hypothesis-generated, seed 42).
- **Log tamper detection**: over 1,000 random tamperings (edit a field, delete an entry, swap two entries, truncate the middle) of chains of length 50, the fraction for which `verify()` fails.
- **Intent verifier**: (a) planted-mismatch catch rate on a fixed test set of 500 mismatched carts (wrong item class, quantity inflated, merchant swapped, currency changed, amount over the intent ceiling); (b) false-mismatch rate on 5,000 benign carts generated from the same simulator with legitimate variation (rounding, equivalent item names, price within the intent ceiling). The planted set is written down and committed before the verifier code is written (test-first).
- **Latency**: per-decision wall time of `Firewall.check` in-process on a fixed 10,000-decision stream (5,000 benign, 5,000 attack, shuffled with seed 42) after a 1,000-decision warm-up; report p50, p99, max; the LLM judge is not called. The measurement machine and Python version are recorded in the provenance.
- **Reason trace**: fraction of decisions whose trace is non-empty, names a layer that fired, and validates against the decision schema.
- **CIs**: Wilson 95% intervals for every proportion above.

## Success threshold
All fixed now:
1. L1 reject rate on mutated mandates = 1.000 (10,000 of 10,000) and accept rate on valid mandates = 1.000 (10,000 of 10,000).
2. Log tamper detection = 1.000 (1,000 of 1,000).
3. Intent verifier planted-mismatch catch rate = 1.000 (500 of 500) and false-mismatch rate on benign carts <= 0.01 (at most 50 of 5,000), with the Wilson upper bound reported.
4. p99 decision latency < 50 ms (the PRD guardrail) and p50 < 5 ms.
5. Reason-trace coverage = 1.000 for approve, step_up and decline.
6. StateStore contract tests give identical results on the memory store and the fakeredis store.
The false-mismatch bound of 0.01 is a stated prior (about the rate at which a human reviewer would still tolerate a prompt on a cart), not tuned on any run.

## Data and split
Simulated only. Mandates and carts come from the in-process simulator (X1) with seed 42. The planted-mismatch set and the benign-cart set are generated once from fixed seeds (42 and 43) and checked in as fixtures before the layer code exists; no layer parameter is tuned on them after they are frozen. There is no train/test split in this task because L1 to L3 have no fitted parameters; the L4 behavioral model's fit and calibration are pre-registered in `x3-eval`.

## Method
1. Write the fixtures and the failing tests (acceptance tests 1 to 9 of the task card).
2. Implement L1, L2, L3, the decision policy, the log and the StateStore.
3. Run the exactness and latency experiments once at the final commit with `python experiments/x2_latency.py --seed 42`; write `results/agentguard/x2_latency.json`.
4. Any failed target is a bug to fix before the result is recorded, except thresholds 3 (false-mismatch) and 4 (latency): if those miss after the final implementation, the number is recorded as a miss and nothing is retuned against the frozen fixtures.

## Baselines
- Latency: a no-op approve-all function (the floor) and a signature-check-only function, so overhead per added layer is visible.
- Intent verifier: an exact-match-only baseline (cart fields compared literally to the intent) for the false-mismatch rate.
- Log: a plain append-only file with no hashing (detects 0 of the tamper classes by construction; included to make the claim concrete).

## What would count as a miss
- Any L1 or log tamper case not detected, or any valid mandate rejected (these are correctness bugs, not statistics; fixed before the result is recorded, and the failing case is described in the handoff).
- Intent false-mismatch rate > 0.01 or planted-mismatch catch rate < 1.000 on the frozen fixtures: reported in "What didn't work".
- p99 >= 50 ms on the recorded machine: reported as a miss with the measured value; no optimisation that changes decisions is allowed afterward.

## Limitations
- The planted mismatches are authored by the same project; they do not show that the verifier handles mismatches an outside attacker would invent (X3's held-out and adaptive attackers address this).
- Latency is in-process and single-threaded on one laptop; it excludes network, the optional LLM call and the Redis store.
- Cryptographic correctness is tested against our own implementation of Ed25519 usage (using the `cryptography` library), not audited.
- Simulated carts only; real merchant catalogues are messier.

## Result
Measured by `experiments/x2_latency.py` on the frozen X1 simulator (seed 42): `results/agentguard/x2_latency.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | L1 rejects every mutated mandate and accepts every valid one | 10,000 of 10,000 and 10,000 of 10,000 (1.0000 each) | met |
| 2 | Log tamper detection = 1.000 | 1,000 of 1,000 | met |
| 3a | Intent verifier planted-mismatch catch = 1.000 | 500 of 500 | met |
| 3b | False-mismatch rate on benign carts <= 0.01 | 0.0922 (95% CI 0.0845 to 0.1005) | **missed** |
| 4 | p99 latency < 50 ms and p50 < 5 ms | p99 1.5465 ms, p50 0.4265 ms | met |
| 5 | Reason-trace coverage = 1.000 | 1.0000 for approve, step_up and decline | met |
| 6 | StateStore contract identical on memory and fakeredis | `tests/agentguard/x2_firewall/test_state_store.py` passes | met |

Overall: partly met (every criterion met except the intent verifier's false-mismatch rate).

The miss is recorded, not hidden: the verifier flagged 461 of 5,000 benign carts against a bound of 50. The causes found
(about 250 flags were artefacts of the fixture generator and about 200 were genuine verifier gaps such as filler
words checked before stemming and plurals of short tokens) are in request REQ-3 in `.agents/requests.md`. The fix was attempted on a new, separately frozen fixture in X2b
(`docs/preregistration/x2b-intent-v2.md`) and also missed. A naive exact-match verifier flags 0.7816 of the
same carts (`metrics.intent_false_mismatch_rate_exact_baseline`), so the rules-first design is far better than
the baseline but not good enough for the stated bound. Latency is wall-clock on one machine and volatile, so it
is excluded from the determinism hash.
