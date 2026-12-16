# Pre-registration: m6-memos

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
Can a rule-based verifier keep investigation memos grounded in the model's own evidence, and how many ungrounded claims does it remove?

## Hypothesis
Memos built only from a structured facts packet (SHAP top-k) contain no ungrounded claims by construction; a memo generator that is allowed to embellish produces them, and the verifier catches all planted false claims.

## Metrics
- **Planted-claim catch rate**: of 300 memos each containing exactly one planted false claim (wrong number, wrong feature name, wrong direction, a feature not in the packet, wrong transaction id), the fraction flagged.
- **False-flag rate** on 1,000 grounded memos.
- **Ungrounded-claim rate before and after the verifier** for a deliberately embellishing generator (a deterministic simulator of a hallucinating writer that adds an unbacked claim to 30% of memos), per memo.
- Wilson 95% intervals for every proportion.

## Success threshold
All fixed now:
1. Planted-claim catch rate = 1.000 (300 of 300).
2. False-flag rate on grounded memos <= 0.02.
3. After the verifier, the ungrounded-claim rate on the embellishing generator is <= 0.01 (before: at least 0.20 by construction, reported).
4. With no API key the template generator is used and no network call is made (test with sockets disabled).
The verifier is also exported for X6 with the same interface.

## Data and split
Simulated transactions with SHAP values from the M3 winner on the simulator. The planted and grounded memo sets are generated from seeds 42 and 43 and committed before the verifier exists. No train/test split: the verifier has no fitted parameters.

## Method
Build the facts packet, the template memo writer, the embellishing writer (simulation only), the rule verifier (number and feature matching; optional LLM judge as a plug-in not evaluated here), freeze the memo sets first, then implement and measure.

## Baselines
No verifier (all memos accepted) and an exact-string matching verifier.

## What would count as a miss
- Catch rate below 1.000 or false-flag rate above 0.02: reported with the failing categories, not retuned against the frozen sets.
- Any network or key requirement discovered in the default path: a bug.

## Limitations
No real LLM output is evaluated, so the embellishing writer is a simulation of hallucination, not a measurement of any model; claims are checked against a structured packet, not against the real world.

## Result
Measured by `experiments/m06_memos.py` on the frozen memo sets: `results/lab/m6_memos.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Planted-claim catch rate = 1.000 (300 of 300) | 1.000 (Wilson CI 0.9874 to 1.0000), 0 missed in every category | met |
| 2 | False-flag rate on grounded memos <= 0.02 | 0.000 (0 of 1,000) | met |
| 3 | Ungrounded-claim rate after the verifier <= 0.01 on the embellishing writer | before 0.311, after 0.000 | met |
| 4 | No API key: template writer, no network call | template writer; sockets-disabled test passes | met |

Overall: met. The exact-string baseline also catches every planted claim but flags 99.5% of grounded memos, which is why
the verifier parses claims instead of matching strings.
