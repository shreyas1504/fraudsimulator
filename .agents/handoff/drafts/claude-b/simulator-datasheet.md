# Simulator datasheet (draft for docs/simulator-datasheet.md): M2 card transaction simulator

Author: claude-b, 2026-12-14. Code: `fraudlab/data/simulator/`. Config: `configs/lab/simulator.yaml`.
Format follows "Datasheets for Datasets" (Gebru et al.), shortened.

## Motivation
- Public fraud data (ULB, PaySim) has no entities (cards, devices, IPs, merchants) and no attack labels by
  type, so it cannot test velocity features, device-sharing rings or per-scenario detection. The simulator
  supplies those with exact ground truth, at zero cost and with no real customer data.
- It is a test bench, not a picture of the world: results on it support relative comparisons (method A vs
  B on the same data), never absolute real-world fraud rates.

## Composition
- Entities: customers (home country/region/coordinates, peak active hour, daily payment rate, spend level,
  home IP), 1-3 devices and 1-2 cards per customer, merchants (MCC, country, risk, e-commerce share,
  popularity, IP), a few colluding merchants.
- Events: contract `payment_attempt` (`contracts/schemas/payment_attempt.schema.json`), `source=card`, with
  `ground_truth = {is_fraud, scenario}`. `scenario` is `benign` or one of `card_testing`,
  `account_takeover`, `device_ring`, `merchant_collusion`. Refunds (merchant collusion only) are events with
  `channel=refund`.
- Size with the shipped config: run `make lab-simulate` and read `data/cache/sim/events_seed42.summary.json`
  (event counts per scenario, events hash). No counts are typed here on purpose.

## Generative assumptions (all in the config)
- Arrivals: each customer's daily rate ~ Gamma(shape, scale); payments over the period ~ Poisson.
- Time of day: hour ~ Normal(peak hour, sd), wrapped at 24; all times UTC (no time zones modelled).
- Merchant choice: a fixed share at 8 favourite merchants in the home country (popularity-weighted), the rest
  uniform over all merchants.
- Amount: lognormal per MCC, shifted by the customer's spend level (log-normal multiplier).
- Channel: e-commerce with the MCC's probability; card-present payments use the merchant's terminal and IP,
  e-commerce uses one of the customer's devices and the home IP.
- Attacks:
  - card testing: a stolen card is probed with tiny amounts in a short burst at one online merchant from an
    attacker device and foreign IP, then sometimes cashed out at a high-risk merchant;
  - account takeover: a victim's card used from a new device in an attacker country, several high-value
    purchases at high-risk merchants within hours;
  - device ring: a ring cycles many compromised cards through a few shared devices and IPs over days; each
    card's first use is on the ring's main device;
  - merchant collusion: mule cards bust out at colluding merchants with ramping amounts and refund abuse.
- Attacker countries never coincide with customer home countries (a deliberate simplification that makes geo
  features easier than in reality).

## Determinism
One master seed; independent child streams (entities, colluding merchants, benign, each scenario) spawned
in a fixed order, so changing one scenario's config does not move any benign event (tested).

## Known limitations
- No time zones, holidays, seasonality, chargeback delays or label noise; labels are perfect and immediate
  (M5 adds delayed and selective labels).
- Attack mechanics are stylised and their parameters are assumptions, not estimates from data.
- Benign customers never share devices; real households do.
- No adversarial adaptation (M6 adds a constrained attacker).

## Uses and non-uses
- Use: feature parity tests (M2), pipeline load and chaos tests (M2b), cross-dataset leaderboard (M3) as one
  of three datasets, queue and selection-bias simulations (M5).
- Do not use: to claim real-world detection rates, or to tune thresholds that are then reported as real.
