# Pre-registration: x2b-intent-v2

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
After fixing the verifier gaps found in X2's recorded miss, does the rules-first intent verifier keep a false-mismatch rate on benign carts at or below the pre-registered bound, measured on a benign fixture it was not developed against, without losing any planted mismatch?

## Hypothesis
X2's miss (461 of 5,000 benign carts flagged on the v1 fixture, bound 0.01) has two causes of roughly equal size: bugs in the v1 fixture generator (the plural was applied after the pack-size suffix or onto a trailing number: "Bookshelf (1 pack)s", "Spa gift card 75s") and real verifier gaps (a filler word was checked before stemming, so "Hydration packs" failed; plurals of short or hyphenated tokens such as "Webcam-HDs"; a detached "s" token). A correct v2 generator plus the three verifier fixes below brings the v2 rate to or below the bound, and planted catch stays exact.

## Metrics
- **False-mismatch rate on v2**: benign carts flagged as a mismatch / 5,000, with a Wilson 95% interval (`intent_false_mismatch_rate_v2`).
- **Planted catch rate**: caught / 500 on the unchanged X2 planted set (`intent_catch_rate_planted_v2`).
- **v1 false-mismatch rate, recomputed with the v2 verifier on the unchanged v1 fixture**, reported next to v2 and never replacing X2's recorded value (`intent_false_mismatch_rate_v1`). Its generator bugs mean it is not expected to reach the bound; it is a regression check, not a target.
- All proportions with Wilson 95% intervals; counts reported.

## Success threshold
All fixed now:
1. `intent_false_mismatch_rate_v2` <= 0.01 (at most 50 of 5,000). The bound is X2's stated prior, unchanged.
2. `intent_catch_rate_planted_v2` = 1.000 (500 of 500).
3. `intent_false_mismatch_rate_v1` is no higher than X2's recorded v1 rate (a fix must not make the old fixture worse).
4. The v2 fixture was frozen before any verifier change: its sha256 is in `tests/agentguard/fixtures/intent_v2/MANIFEST.json`, committed in a commit that precedes every commit touching `agentguard/layers/intent*.py` (a test checks git order).
5. Every verifier change is one of the three pre-registered fixes (below), each a general rule with a unit test, and none is a per-example exception.

## Data and split
- Planted set: the X2 planted fixture, unchanged (seed 42).
- v1 benign fixture: the X2 benign fixture, unchanged (seed 43, retained for the regression check only).
- **v2 benign fixture (new, seed 44)**: 5,000 carts generated from the frozen X1 simulator (tag `x1-frozen`) by a corrected generator, `experiments/x2_fixtures_v2.py`. Allowed legitimate variation, applied to the *item name only*, each in its correct grammatical order: case changes, singular/plural of the item head noun, hyphen/space interchange, a pack-size suffix such as "(2 pack)" added after the noun is final, extra whitespace; unit prices rounded by up to a few cents and always within the ceiling. Plurals are never applied to a pack-size suffix, a number or a unit token. The generator is deterministic and has its own tests.
- No train/validation/test split: the verifier has no fitted parameters. The v2 fixture is the evaluation set and is used once for the reported number; it may be inspected only to confirm the fixture itself is well formed, not to design fixes (the fixes below are fixed before it exists).

## Method
1. Write the v2 generator and its tests, generate the v2 fixture and `MANIFEST.json` (sha256, seed, counts), and commit them alone, before touching the verifier.
2. Apply exactly these three fixes, each with a unit test on hand-written examples that are not drawn from the v2 fixture: (a) stem tokens before the filler-word check; (b) singular/plural matching of short and hyphenated tokens by a general suffix rule; (c) treat a detached trailing "s" token as a plural marker of the preceding noun.
3. Run `python experiments/x2b_intent_v2.py --seed 42` once at the final commit; write `results/agentguard/x2b_intent_v2.json`.
4. If a pre-registered target misses, report the miss; do not add further fixes against v2. A new fix needs a new pre-registration and a new fixture (v3).

## Baselines
- X2's verifier (before the fixes), measured on v2 as well, so the improvement is paired on the same carts (`intent_false_mismatch_rate_v2_before`).
- The exact-match-only verifier, as in X2.

## What would count as a miss
- v2 false-mismatch rate above 0.01, or planted catch below 1.000: reported in "What didn't work", with the failing categories listed but not fixed on the same fixture.
- A v1 rate higher than X2's recorded rate: the fixes regressed something; reported and investigated before merge.
- Any evidence the v2 fixture was inspected to design a fix, or a verifier commit before the manifest commit: the result is discarded and the fixture is replaced (v3 with a new seed).

## Limitations
- The same author writes the generator and the verifier; the allowed-variation list above is written by the integrator, but the carts are still simulated and cleaner than real merchant catalogues.
- A rules-first verifier on simulated item names says little about real product titles; the optional LLM judge is not evaluated here.
- One fixture, one seed: the Wilson interval reflects sampling of carts, not variation across generators.

## Result
Measured by `experiments/x2b_intent_v2.py` on a v2 benign fixture frozen before any verifier change (seed 44):
`results/agentguard/x2b_intent_v2.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | `intent_false_mismatch_rate_v2` <= 0.01 (at most 50 of 5,000) | 0.0280 (140 of 5,000; 95% CI 0.0238 to 0.0329) | **missed** |
| 2 | `intent_catch_rate_planted_v2` = 1.000 | 500 of 500 | met |
| 3 | v1 rate no higher than X2's recorded rate | 0.0390 (`intent_false_mismatch_rate_v1`), against 0.0922 recorded by X2 | met |
| 4 | v2 fixture frozen before any verifier change | `fixture_frozen_first` is true (commit order checked by a test) | met |
| 5 | Every change is one of the three pre-registered fixes | met by the task gate (`results/gates/x2b-intent-v2.json`) | met |

Overall: partly met (the three fixes lowered the false-mismatch rate on the v2 fixture from 0.0350 to 0.0280, but not
to the bound of 0.01).

The bound was X2's stated prior and was not moved. The remaining false mismatches are listed by category in
`metrics.failing_categories_v2` of the results file. The claim to make is that the rules-first verifier catches every planted
mismatch and flags a few percent of benign carts, not that it meets the one-percent bound; the exact-match
baseline flags 0.9514 of the same fixture.
