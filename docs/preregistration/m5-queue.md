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
pending
