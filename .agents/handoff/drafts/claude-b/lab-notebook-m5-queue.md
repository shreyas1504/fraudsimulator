# Lab notebook: m5-queue (analyst queue simulator)

All numbers below are from `results/lab/m5_queue.json` (seed 42, seeds 2000-2099, config hash
`0918fc64...`); the provenance block in that file records the git SHA and data hash.

## What ran
`python experiments/m05_queue.py --seed 42` per `docs/preregistration/m5-queue.md`.
Alert pool: the top 2% of logistic-regression scores on the simulator's validation and test events,
1,121 alerts, fraud share 0.405, mean amount $149.07. Arrivals follow the simulator's hour-of-day
profile; 10 analysts, mu = 4 reviews/hour, 24 h deadline, 30 days per seed.

## Result: validity check FAILED, so policy results are withheld
Pre-registered check: M/M/c with c=10, mu=4, random order, 100,000 arrivals (10,000 warm-up),
simulated mean wait within 5% of Erlang-C at utilisation 0.5, 0.8 and 0.95.

| rho | relative error | pass |
|---|---|---|
| 0.5 | 0.112 | no |
| 0.8 | 0.038 | yes |
| 0.95 | 0.078 | no |

Per the pre-registration ("Validity failure: the simulation is not trusted and no policy result
is reported"), criteria 2 and 3 are marked withheld and no figure is written. I did not change the
check, the tolerance or the seed after seeing this.

## Why it failed: the check is underpowered, not (on the evidence) the engine
Two diagnostics, both reported in the JSON and neither a criterion:
- **Power of the pre-registered check**: the same 100,000-arrival check on 40 independent seeds
  passes 45% (rho 0.5), 52.5% (rho 0.8) and 20% (rho 0.95) of the time. A correct engine would
  fail it most of the time; mean waits at c=10 are tiny and heavy-tailed, so 100,000 arrivals
  carry roughly +-5% sampling noise.
- **Supplementary 2,000,000-arrival runs (3 seeds)**: signed relative errors are
  [+0.003, -0.025, +0.031] at rho 0.5, [-0.006, +0.014, -0.001] at rho 0.8 and
  [-0.009, +0.049, +0.001] at rho 0.95: centred on zero, no sign of bias.
- The unit test (M/M/2, 1M arrivals, seed 7) passes; c=2 has larger mean waits and less noise.

## Unreported results (kept in the JSON for review only, not claims)
`metrics.unreported_results_for_review` holds what the policy comparison would have shown. They are
not reported as findings until the validity question (D-10) is settled. Noted for the reviewer:
at utilisation 1.0 the expected-loss gain over FIFO is small (+0.014), so criterion 2 would not hold
at every overloaded level even if validity passed.

## Surprises
- Erlang-C noise at c=10: I expected 100,000 arrivals to be plenty; it is not for a 5% relative bar.
- First small-config fixture failed validity too, which is how this was found before the real run.

## Open
- D-10 (user/cursor): amend the validity check (more arrivals, or a tolerance tied to its
  standard error) and rerun, or keep M5-queue as "validity failed, no result".

## 2026-12-14: rerun under amendment A1 (m5-queue-rerun)

Source: `results/lab/m5_queue.json` (seed 42, config hash 0005897c…, git_dirty false). The earlier failed
official run stays in git history; its numbers (0.112 / 0.038 / 0.078) are recomputed in the results file
under `registered_check_superseded`, so it's clear what was replaced.

- **Validity (A1): pass.** Mean signed relative error over 5 runs × 2,000,000 arrivals (seeds 4000–4004):
  +0.0091 (se 0.0130) at ρ 0.5, −0.0083 (se 0.0029) at ρ 0.8, −0.0129 (se 0.0112) at ρ 0.95.
- **Criterion 2, overload gain: miss.** Expected-loss vs FIFO, relative $ caught: +0.014 [0.013, 0.016]
  at ρ 1.0 (bar is ≥ 0.10), +0.496 at ρ 1.2, +1.171 at ρ 1.5. Fails because ρ 1.0 misses; published as a miss.
- **Criterion 3, equal at ample capacity: pass.** Max |difference| 0.000 at ρ 0.5, 0.001 at ρ 0.7 (< 0.02).
- **Staffing curve:** smallest team catching 95% of $: expected-loss 4, FIFO 12, probability 12.
- Interpretation: ordering by expected loss matters only once the queue is actually overloaded; at
  exactly full utilisation almost everything still gets reviewed in time, so the gain is small.
