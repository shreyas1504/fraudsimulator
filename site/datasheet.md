# Datasheet: the M2 card transaction simulator

Format after "Datasheets for Datasets" (Gebru et al.), shortened. Drafted by the lab owner (claude-b) and finalised here.
Code: [`fraudlab/data/simulator/`](https://github.com/shreyas1504/fraudsimulator/tree/main/fraudlab/data/simulator).
Configuration: [`configs/lab/simulator.yaml`](https://github.com/shreyas1504/fraudsimulator/blob/main/configs/lab/simulator.yaml).

## Motivation

The public fraud datasets have no entities. ULB's features are anonymised principal components, and PaySim has no
devices, IPs or merchants. Neither labels attacks by type. So they cannot test velocity features, device-sharing rings or
per-scenario detection. The simulator supplies those with exact ground truth, at no cost and with no real customer
data.

It is a test bench, not a picture of the world. Results on it support relative comparisons, such as method A against
method B on the same data. They never support absolute real-world fraud rates.

## Composition

- **Entities.** Customers have a home country, region and coordinates, a peak active hour, a daily payment rate, a spend
  level and a home IP. Each has 1 to 3 devices and 1 to 2 cards. Merchants have a category code, a country, a risk
  level, an e-commerce share, a popularity and an IP. A few merchants collude.
- **Events.** Each event is a `payment_attempt` (the shared contract) with `source=card` and
  `ground_truth = {is_fraud, scenario}`. The scenario is `benign` or one of `card_testing`, `account_takeover`,
  `device_ring` or `merchant_collusion`. Refunds appear only in merchant collusion.
- **Size.** With the shipped configuration and seed 42, the stream has 140,094 events, 1,616 of them fraud
  (`results/lab/m2_parity.json`). Of those events, 2,914 arrive out of order and 149 are later than the allowed
  lateness and are dropped. This is the stream M2, M3, M4 and M7 use.

## Generative assumptions (all in the configuration)

- **Arrivals.** Each customer's daily rate is drawn from a Gamma distribution, and payments over the period are Poisson.
- **Time of day.** Normal around the customer's peak hour, wrapped at 24 hours. Every time is UTC; there are no time
  zones.
- **Merchant choice.** A fixed share of payments go to favourite merchants in the home country, weighted by
  popularity; the rest are uniform over all merchants.
- **Amount.** Lognormal per merchant category, shifted by the customer's spend level.
- **Channel.** E-commerce with the category's probability. Card-present payments use the merchant's terminal and IP;
  e-commerce payments use one of the customer's devices and the home IP.
- **Attacks.**
  - Card testing: tiny probes in a short burst at one online merchant, sometimes followed by a cash-out.
  - Account takeover: a new device in an attacker country, then several high-value purchases within hours.
  - Device ring: many compromised cards cycled through a few shared devices and IPs over days.
  - Merchant collusion: mule cards busting out at colluding merchants, with refund abuse.

## Determinism

There is one master seed. Independent child streams for entities, colluding merchants, benign traffic and each attack
scenario are spawned in a fixed order. As a result, changing one scenario's configuration moves no benign event, and a
test checks this.

## Known biases and limitations

- **Geography is too easy.** Attacker countries never coincide with customers' home countries, which makes geographic
  features easier than in reality.
- **Labels are perfect and immediate.** There are no chargeback delays and no label noise. M5 adds delayed and
  selective labels on top.
- **No calendar effects.** There are no time zones, holidays or seasonality.
- **Households don't share devices.** Benign customers never share a device; real households do.
- **Attacks are stylised.** Their parameters are assumptions, not estimates from data.
- **Attackers don't adapt.** M6 adds a constrained attacker against the detector.

## Uses and non-uses

- **Use** it for feature parity tests (M2), pipeline load and chaos tests (M2b), as one of three datasets on the
  leaderboard (M3), for decision and conformal experiments (M4), for queue and selection-bias simulations (M5), and for
  serving and incident replays (M7).
- **Do not use** it to claim real-world detection rates, or to tune thresholds that are then reported as real.
