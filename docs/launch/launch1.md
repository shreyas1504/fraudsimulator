# Launch 1: the firewall and the leaky-vs-honest result

Version 1.0.0. All data is simulated; nothing here is a production security system. Every number below is
read from a file in `results/` and carries its provenance (git SHA, config hash, data hash, seed).

## What shipped

- **The honest-versus-leaky fraud result (M1).** A faithful copy of a leaky pipeline scores a PR-AUC of 1.0000; the honest
  pipeline scores 0.2916 on the time-ordered test split. The inflation is 0.7084 PR-AUC points. This run is on the labelled
  synthetic stand-in; the run on the real ULB file waits for the data checksums (decision D-3).
  Source: `results/lab/m1_leaky_vs_honest.json`.
- **AgentGuard, the firewall (X2).** Four layers (signed mandates, policy, intent, behaviour), a cost-based decision and a
  tamper-evident log. Every mutated mandate is rejected, every valid one accepted, and the p99 decision latency is 1.5465 ms.
  Source: `results/agentguard/x2_latency.json`.
- **The v2 intent verifier (X2b)**, measured on a fixture frozen before the fixes. Source: `results/agentguard/x2b_intent_v2.json`.
- **AgentPay-Bench and the evaluation (X1, X3).** Three splits (development, calibration, evaluation), seven attack types, held-out
  variants only in the evaluation split, a calibrated policy, ablations and an adaptive attacker.
  Sources: `results/agentguard/x3_eval.json`, `results/agentguard/x3_adaptive.json`.
- **The Agent Arena (X4)**, a Streamlit page that replays an attack against the firewall layer by layer, with the cold-start
  time in `results/arena_coldstart.json`. See [`docs/arena.md`](../arena.md).
- **A packaged benchmark release (X4)**: dataset card generator, contribution guide for new attacks, and `CITATION.cff`.
  Publishing to Hugging Face and Zenodo needs the owner's accounts (decisions D-4 and D-9).
- **Process:** a task board with merge gates, pre-registrations written before each experiment, and decision records
  ([`docs/decisions/`](../decisions/)). `make doctor` enforces that the project needs no paid service and no key.

## What did not work

These are the pre-registered thresholds that were missed. Each is also in the `## Result` section of its pre-registration.
Nothing was retuned after the fact.

- `x3_eval: north_star`. The macro catch rate is 0.8583 (95% CI 0.8576 to 0.8591) against a target of 0.90. Six of the seven
  attack types are caught on every evaluation session; hijacked credentials are caught on 0.0080 of them, because a thief
  using the real keys inside the granted scope looks like the user to every layer. That one type caps the average.
- `x3_eval: false_block`. The false-block rate on benign sessions is 0.0040 against a bound of 0.001. Confirmations per 1,000
  benign payments are 2.0083 against a budget of 2.
- `x3_adaptive: hardening`. An adaptive attacker still evades the hardened firewall on hijacked credentials and
  scope-creep splits, every time, at every budget. Mean evasion at the largest budget fell from 0.3810 to 0.2857, helped by
  the runaway-retry type only.
- `x3_adaptive: hardening_gain.hijacked_credentials` and `x3_adaptive: hardening_gain.scope_creep_split`. These are the two
  types for which the hardening gain was required to be at least 0.10 and was not reached.
- `x2_latency: intent_false_mismatch`. The first intent verifier flagged 0.0922 of benign carts against a bound of 0.01.
- `x2b_intent_v2: false_mismatch_v2`. After the three pre-registered fixes, 0.0280 of benign carts on the frozen v2
  fixture are still flagged. Planted mismatches are caught on every one.

Also worth saying plainly: in M1 the ablation did not support the pre-registered guess about scoring on the fit rows
(that step moved PR-AUC the other way); the time split was the second largest cause. The M1 run is on stand-in data.

## How to reproduce

```
make setup
make doctor reproduce
make readme            # regenerates the headline table from results/
python scripts/launch_gate.py --launch 1 --full
```

`make reproduce` regenerates every results file with its fixed seed and checks that the results hash does not change.
Latency numbers depend on the machine and are excluded from that hash.
