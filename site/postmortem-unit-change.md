# Postmortem: an upstream unit change silently shrinks every amount

!!! note "A simulated incident"
    This incident was staged on purpose, on simulated data, to practise detection and response. The replay is
    `api/incident.py` (`python -m api.incident --seed 42`). Every number below is read from
    `results/serving/m7_incident.json` and is fixed by the seed; times are simulated event time.

Blameless format: the question is how the system let this happen, not who did it.

## Summary

An upstream payment gateway release started filling `amount_cents` with whole dollars, so a payment of `7450` cents
arrived as `74`. The events were still valid `payment_attempt` messages (a non-negative integer), so the
schema check in `/score` accepted them. Three things then went wrong at once:

- the model's `log_amount` input fell by about 4.6;
- the card's 30-day amount history in Redis started filling with dollar values;
- the cost policy's expected fraud loss on each payment, which is proportional to the amount, shrank 100-fold.

The policy therefore approved payments it would have stepped up or declined.

The input drift monitor on `log_amount` fired 40.8 simulated minutes after the first bad event, after 97 corrupted
requests, and the upstream fix landed on the next event. With the monitor, the incident cost nothing measurable. A
replay without it shows what it prevented.

## Impact

The incident window runs from the first bad event to the end of the test period: 7,820 card payments over 3.2 simulated
days, with 55 frauds among them. Costs use the lab's assumed decision costs (`configs/lab/costs.yaml`) with the true
amounts and labels.

| Replay of the same 7,820 payments | Frauds approved | Fraud loss (USD) | Total decision cost (USD) |
| --- | --- | --- | --- |
| No incident | 19 of 55 | 729.38 | 2509.06 |
| Incident, detected by the monitor, fixed on the next event | 19 of 55 | 729.38 | 2488.06 |
| Incident, never detected | 38 of 55 | 7860.99 | 7860.99 |

- Left undetected, the bug doubles the number of frauds that get through and adds 5351.93 USD of cost over the window.
  It approves every payment: the total cost equals the fraud loss, so there are no step-ups or declines left at all.
- With the monitor, the detected replay approved the same 19 frauds as the clean replay.   Its total is slightly lower
  because fewer payments were stepped up while the amounts looked small.
- No residual cost after the fix (`residual_excess_cost_after_fix_usd` is 0.00), even though the dollar-sized
  amounts stay in the 30-day history.
- No request failed: 0 server errors in every replay.

## Timeline (simulated time, from the first bad event)

| Time | Event |
| --- | --- |
| 0 min | The upstream release starts sending whole dollars in `amount_cents`. Schema validation passes. |
| 0 to 40.8 min | 97 corrupted payments are scored. The 500-event drift window slowly fills with tiny amounts. |
| 40.8 min | The PSI of `log_amount` over the last 500 scored events reaches 0.2511, above the 0.25 alert line. The monitor fires. |
| next event | The upstream fix lands (modelled as instant, so this is a lower bound on the exposure). |

On the clean replay of the whole test period, the same monitor never fired (0 alert episodes); its highest PSI was
0.0737.

## Root cause and contributing factors

- **Root cause.** The field name says cents, but nothing checks that the values are cents. The `payment_attempt`
  contract types `amount_cents` as a non-negative integer, and whole dollars satisfy that.
- **Contributing factor: the policy trusts the amount completely.** The amount drives both the expected fraud loss
  and the model's inputs, so one unit error moves every decision in the same direction (towards approve).
- **Contributing factor: corrupted values persist.** The online store keeps each payment's amount for 30 days, so bad
  values outlive the bug. In this replay they cost nothing after the fix, but a longer incident would leave more of them
  behind.
- **Latent hazard found while writing this.** The online store divides by the median of the card's earlier amounts.
  Whole-dollar values turn small payments into `0`. If more than half of a card's 30-day history were `0`, that median
  would be zero and `/score` would fail with a server error. It did not happen in this replay (0 server errors), but
  nothing prevents it. Filed to the feature store's owner in `.agents/requests.md`.

## What went well

- The drift monitor fired within the first hour on a shift that no schema check could see, and it was quiet on clean
  data.
- The incident could be replayed exactly. The three replays share the seed, the model and the event stream, so the
  dollar impact is a difference between runs, not an estimate.

## What went badly

- Detection depended on a single statistical monitor on a single feature. A bug that shifted amounts by a smaller
  factor would take longer to cross the line, or never cross it.
- The schema gave a false sense of safety: "valid" only meant "well typed".

## Action items

| Action | Type | Status |
| --- | --- | --- |
| Keep the `log_amount` drift monitor (`api/monitor.py`) on the scoring path, with its alert wired to a page | detect | done in the replay; production wiring out of scope (local service) |
| Add a contract-level unit guard: amounts per merchant and channel must stay within a band learned from the training period, checked before scoring | prevent | proposed for the next contract version |
| Monitor every model input, not only `log_amount` | detect | proposed |
| Make the 30-day median ratio safe when the median is zero | prevent | requested from the feature store's owner |
| Add the replay to `make reproduce`, so a change to the model, policy or features re-measures this incident | verify | done |

## Supporting data

- Results: [`results/serving/m7_incident.json`](https://github.com/shreyas1504/fraudsimulator/blob/main/results/serving/m7_incident.json),
  also listed on the [results page](results.md).
- Code: [`api/incident.py`](https://github.com/shreyas1504/fraudsimulator/blob/main/api/incident.py),
  [`api/monitor.py`](https://github.com/shreyas1504/fraudsimulator/blob/main/api/monitor.py).
- Service: [ADR-020](https://github.com/shreyas1504/fraudsimulator/blob/main/docs/decisions/ADR-020-fastapi.md).
