# Lab notebook: X2b intent verifier v2

Pre-registration: `docs/preregistration/x2b-intent-v2.md`. Results: `results/agentguard/x2b_intent_v2.json`
(git_sha fd5d365, seed 42, config_hash 5d281a41..., data_hash a2561228...). All numbers below come from that file.

## Order of work (each its own commit)
1. `test(x2b): freeze the v2 benign fixture (seed 44) with MANIFEST.json` (sha256 8dde69da...), before any
   verifier change. Generator: `experiments/x2_fixtures_v2.py`, 5 tests.
2. Failing tests for the three fixes on hand-written names not drawn from v2 (`test_verifier_v2.py`, 372d8b1).
3. The three fixes in `agentguard/layers/l3_intent.py` (fbd2f1d): (a) stem before the filler check, (b) a general
   plural suffix rule (`ies`->`y`; `es` after s/x/z/ch/sh; `s` after a letter, never `ss`, never on a pure number),
   (c) a detached trailing `s` token is dropped as a plural marker. `FILLER` unchanged. The X2 normaliser is
   kept unchanged as `normaliser="x2"` (policy key `l3.normaliser`, default `v2`) for the paired baseline;
   `experiments/x2_latency.py` and its disclosure test are pinned to `x2`, and the X2 run reproduces
   byte-identically (decisions_hash unchanged, 0.0922).
4. Experiment script (fd5d365), then one run at that commit.

## Result (one run)
| metric | value | 95% Wilson | n | pre-registered target |
|---|---|---|---|---|
| false mismatch on v2 | 0.028 (140) | 0.0238-0.0329 | 5,000 | <= 0.01: **missed** |
| same carts, X2 verifier (`_v2_before`) | 0.035 (175) | 0.0303-0.0405 | 5,000 | paired baseline |
| same carts, exact match only | 0.9514 | 0.9451-0.9570 | 5,000 | baseline |
| planted catch | 1.000 | 0.9924-1.000 | 500 | = 1.000: met |
| v1 false mismatch, v2 verifier | 0.039 (195) | 0.0340-0.0447 | 5,000 | <= X2's 0.0922: met |
| fixture frozen first | true | | | met |

## What didn't work
The v2 rate (0.028) misses the bound by almost 3x. Failing carts by category: apparel 54, groceries 48, books 38.
The examples in the results file point to fix (b) itself, a general rule that is wrong for some singular nouns
and plurals the X2 stemmer happened to match:
- `Hoodies` -> `hoody` by `ies`->`y`, but `Hoodie` stays `hoodie` (X2 matched both as `hoodi`);
- `cases` -> `cas` by `es`-after-`s`, but `case` stays `case`;
- singular `atlas` -> `atla` by the final-`s` rule, while `atlases` -> `atlas`.
So the fixes trade some X2 gaps for new ones; the net paired gain on v2 is only 0.035 -> 0.028.
Not fixed here (prereg Method 4). A v3 needs its own pre-registration and fixture. A candidate rule for that
pre-registration: compare the two names by trying both stems (match if any plausible singular of one equals any
plausible singular of the other), instead of one canonical stem per token.

## Limitations
Same author for generator and verifier; simulated names; one fixture seed. See the results file.
