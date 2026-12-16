# Pre-registration: m5-queue

Status: pre-registered
Registered by: cursor (integrator), before the owner runs the experiment. Never edited after results exist.

## Question
Does ordering the review queue by expected dollar loss catch more fraud value within the 24-hour deadline than first-in-first-out or fraud-probability ordering, and how many analysts are needed?

## Hypothesis
Under overload (arrival value exceeds review capacity) expected-loss ordering catches materially more dollars within 24 hours than FIFO, probability ordering lies between, and when capacity is ample the three policies are indistinguishable.

## Metrics
- **$ caught within 24 hours** (sum of amounts of fraudulent alerts reviewed before their deadline), per policy; **expired alerts**; **backlog** at the end; **p50 and p95 time to review**.
- Paired comparison across 100 simulation seeds (same arrivals for every policy); 95% CI by bootstrap over seeds.
- **Validity check**: for an M/M/c configuration with random order, the simulated mean wait must match the Erlang-C value within 5% over 100,000 arrivals.
- **Staffing curve**: analysts N versus $ caught; report the smallest N reaching 95% of the maximum $ caught under each policy.

## Success threshold
All fixed now:
1. Validity: simulated mean wait within 5% of the Erlang-C theoretical value for three (lambda, mu, c) settings with utilisation 0.5, 0.8 and 0.95.
2. At utilisation >= 1.0, expected-loss ordering catches at least 10% more $ within 24 hours than FIFO, with the paired 95% CI lower bound above 0.
3. At utilisation <= 0.7 the three policies differ by less than 2% in $ caught (they should not matter when capacity is ample).
4. Deadline accounting: an alert reviewed after its deadline never counts as caught (property test).
Thresholds 2 and 3 are priors.

## Data and split
Simulated only: alert streams drawn from the lab simulator's scored events (fraud probability from a logistic regression fitted on the simulator training split, so this task does not wait for the leaderboard; amounts from the simulator), arrival process Poisson with hourly rates from the simulator's daily profile, review service time exponential with rate mu per analyst-hour, 24-hour deadline, 30 simulated days per seed, seeds 2000 to 2099. No train/test split.

## Method
Implement the heapq discrete-event simulation, validate against Erlang-C, run the three policies on identical arrivals for each utilisation, aggregate, compute the staffing curve, write `results/lab/m5_queue.json`.

## Baselines
FIFO is the baseline; probability ordering is the second comparison.

## What would count as a miss
- Expected-loss ordering less than 10% better at overload (or CI including 0): reported; the README says the ordering does not matter much in this simulation.
- Policies differing by 2% or more at low utilisation: indicates a simulation artefact; investigated before reporting.
- Validity failure: the simulation is not trusted and no policy result is reported.

## Limitations
Review time is exponential and analysts are identical; real analysts vary and cases have different handling times. Alerts do not interact. Amounts and probabilities come from simulated data.

## Result
Measured by `experiments/m05_queue.py` (100 seeds, 2000 to 2099; validity under amendment A1, seeds 4000 to 4004):
`results/lab/m5_queue.json`.

| # | Criterion | Measured | Verdict |
| --- | --- | --- | --- |
| 1 | Validity (amendment A1): mean signed error within +/-5% of Erlang-C at utilisation 0.5, 0.8, 0.95 | +0.0091, -0.0083, -0.0129 | met |
| 2 | At utilisation >= 1.0, expected-loss ordering catches >= 10% more $ than FIFO, CI lower bound > 0 | 1.0: +0.0145 (CI 0.0134 to 0.0157); 1.2: +0.4960; 1.5: +1.1706 | **missed** at 1.0 |
| 3 | At utilisation <= 0.7 the policies differ by < 2% | max difference 0.0000 at 0.5, 0.0010 at 0.7 | met |
| 4 | An alert reviewed after its deadline never counts as caught | property test `tests/fraudlab/m5_queue/test_des.py` | met |

The registered single-run validity check (superseded by A1) failed, as recorded in D-10 and in the file.

Overall: partly met. The engine is valid and ordering does not matter when capacity is ample. Under overload the gain of
expected-loss ordering grows steeply with load (+50% of FIFO's dollars at utilisation 1.2, +117% at 1.5), but at
utilisation 1.0 it is only +1.4%, below the pre-registered 10%. As the miss rule requires, `README.md` states that the
ordering matters little in this simulation at that load.

## Amendments

### A1: validity check sized so that a correct engine passes (2026-12-14)
- Authorised by: the owner, decision D-10 ("amend"), 2026-12-14. Text written by the integrator (cursor) on request REQ-9 from claude-b. The experimenter did not edit this file.
- Reason: the check as registered (100,000 arrivals, one run per setting, within 5% of Erlang-C) is underpowered. On scratch seeds 900000 and above (not the official seeds) a correct engine at c = 10, mu = 4, warm-up 10,000 passes it only 45% of the time at utilisation 0.5, 52.5% at 0.8 and 20% at 0.95. One run of 2,000,000 arrivals over 20 scratch seeds had a relative-error standard deviation of 0.013, 0.007 and 0.018 at the three utilisations. The check was measuring noise, not the engine.
- Results seen before this amendment: the official run (seed 42) failed the registered check, with relative errors of 0.112, 0.038 and 0.078 at utilisation 0.5, 0.8 and 0.95, so under the registered rule no policy result was reported. The results file nevertheless holds a withheld policy table, which shows a small expected-loss gain at utilisation 1.0 (+1.4%); the experimenter and the integrator know that this table exists and roughly what it says. The criteria below were not chosen to change that table: criteria 2 and 3 are untouched and a miss at utilisation 1.0 is expected to be reported as a miss.
- Changes: the validity check in "Metrics" and success threshold 1 are replaced by this one. For each of the three (lambda, mu, c) settings (utilisation 0.5, 0.8 and 0.95; c = 10, mu = 4), run 5 independent runs of 2,000,000 arrivals each with 10,000 arrivals of warm-up discarded, using validity seeds 4000 to 4004 (distinct from the policy seeds 2000 to 2099 and from the scratch seeds above), with a random-order discipline. The setting passes when the mean over the 5 runs of the signed relative error of the simulated mean wait against the Erlang-C value is within +/-5%. All three settings must pass. The signed error of every run, the mean and its standard error are written to the results file. The scratch evidence puts the standard deviation of that mean near 0.008 at the highest utilisation, so a correct engine passes essentially always while a 5% bias still fails.
- Unchanged: the question, the hypothesis, success thresholds 2 to 4, the policy comparison data (30 simulated days, seeds 2000 to 2099, 100 seeds), the staffing curve, the baselines, and every miss condition. A validity failure under the amended check still means that no policy result is reported. The README rule stands: a miss at utilisation 1.0 is published as a miss.
