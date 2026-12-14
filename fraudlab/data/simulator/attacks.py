"""Attack scenarios, each tagged with its ``scenario`` in ``ground_truth``:
card_testing, account_takeover, device_ring, merchant_collusion."""

from __future__ import annotations

from typing import Any

import numpy as np

from fraudlab.data.simulator.entities import Entities, ip_from_index

SCENARIOS = ("card_testing", "account_takeover", "device_ring", "merchant_collusion")


def expected_scenario_events(cfg: dict[str, Any]) -> dict[str, float]:
    """Mean number of events per scenario implied by the config."""
    a = cfg["attacks"]
    ct, ato, ring, col = (a[s] for s in SCENARIOS)
    return {
        "card_testing": ct["campaigns"] * (ct["probes_min"] + ct["probes_mean"] + ct["cashout_prob"]),
        "account_takeover": ato["incidents"] * (ato["events_min"] + ato["events_mean"]),
        "device_ring": ring["rings"]
        * (ring["cards_min"] + ring["cards_extra_mean"])
        * ring["txns_per_card_mean"],
        "merchant_collusion": col["merchants"]
        * col["mule_cards_per_merchant"]
        * col["txns_per_card_mean"]
        * (1 + col["refund_prob"]),
    }


def _attacker_geo(cfg: dict[str, Any], country: str) -> dict[str, Any]:
    g = cfg["attacker_countries"][country]
    return {"country": country, "region": f"{country}-R0", "lat": g["lat"], "lon": g["lon"]}


def _event(ts, customer, card, merchant, mcc, cents, channel, device, ip, geo, scenario) -> dict:
    return {
        "event_ts": round(float(ts), 3),
        "customer_id": customer,
        "card_id": card,
        "merchant_id": merchant,
        "merchant_category": str(mcc),
        "amount_cents": max(1, int(cents)),
        "channel": channel,
        "device_id": device,
        "ip": ip,
        "geo": geo,
        "ground_truth": {"is_fraud": True, "scenario": scenario},
    }


def _risky_online(ent: Entities, min_risk: float) -> np.ndarray:
    m = ent.merchants
    return np.flatnonzero((m["p_ecom"].to_numpy() >= 0.5) & (m["risk"].to_numpy() >= min_risk))


def _period(cfg: dict[str, Any]) -> tuple[float, float]:
    start = float(cfg["start_ts"])
    return start, start + cfg["days"] * 86400.0


def _all_cards(ent: Entities) -> np.ndarray:
    return np.array([c for cards in ent.customer_cards.values() for c in cards])


def _take(rng: np.random.Generator, pool: np.ndarray, k: int, what: str) -> np.ndarray:
    if k > len(pool):
        raise ValueError(f"{what}: need {k}, only {len(pool)} available")
    return rng.choice(pool, size=k, replace=False)


def card_testing(cfg: dict[str, Any], ent: Entities, rng: np.random.Generator) -> list[dict]:
    c = cfg["attacks"]["card_testing"]
    t0, t1 = _period(cfg)
    mer = ent.merchants
    probe_pool = _risky_online(ent, 0.2)
    cash_pool = _risky_online(ent, 0.6)
    attackers = list(cfg["attacker_countries"])
    victims = _take(rng, _all_cards(ent), c["campaigns"], "card_testing victim cards")
    out = []
    for k, card in enumerate(victims):
        cid = ent.card_owner[card]
        geo = _attacker_geo(cfg, attackers[rng.integers(len(attackers))])
        device, ip = f"atk-ct-{k:04d}", ip_from_index("100.64", k)
        start = rng.uniform(t0, t1 - c["burst_minutes"] * 60 - 3 * 3600)
        merchant = mer.index[rng.choice(probe_pool)]
        n = c["probes_min"] + rng.poisson(c["probes_mean"])
        times = np.sort(start + rng.uniform(0, c["burst_minutes"] * 60, n))
        amounts = rng.integers(c["probe_min_cents"], c["probe_max_cents"] + 1, n)
        for ts, cents in zip(times, amounts, strict=True):
            out.append(
                _event(ts, cid, card, merchant, mer.at[merchant, "mcc"], cents, "ecom", device, ip, geo, "card_testing")
            )
        if rng.random() < c["cashout_prob"]:
            target = mer.index[rng.choice(cash_pool)]
            cents = np.exp(rng.normal(c["cashout_mu"], c["cashout_sigma"])) * 100
            ts = times[-1] + rng.uniform(600, 7200)
            out.append(
                _event(ts, cid, card, target, mer.at[target, "mcc"], cents, "ecom", device, ip, geo, "card_testing")
            )
    return out


def account_takeover(cfg: dict[str, Any], ent: Entities, rng: np.random.Generator) -> list[dict]:
    c = cfg["attacks"]["account_takeover"]
    t0, t1 = _period(cfg)
    mer = ent.merchants
    pool = _risky_online(ent, 0.6)
    attackers = list(cfg["attacker_countries"])
    victims = _take(rng, ent.customers.index.to_numpy(), c["incidents"], "account_takeover victims")
    out = []
    for k, cid in enumerate(victims):
        geo = _attacker_geo(cfg, attackers[rng.integers(len(attackers))])
        device, ip = f"atk-ato-{k:04d}", ip_from_index("100.65", k)
        card = ent.customer_cards[cid][0]
        start = rng.uniform(t0, t1 - c["window_hours"] * 3600)
        n = c["events_min"] + rng.poisson(c["events_mean"])
        times = np.sort(start + rng.uniform(0, c["window_hours"] * 3600, n))
        for ts in times:
            m = mer.index[rng.choice(pool)]
            cents = np.exp(rng.normal(c["amount_mu"], c["amount_sigma"])) * 100
            out.append(
                _event(ts, cid, card, m, mer.at[m, "mcc"], cents, "ecom", device, ip, geo, "account_takeover")
            )
    return out


def device_ring(cfg: dict[str, Any], ent: Entities, rng: np.random.Generator) -> list[dict]:
    c = cfg["attacks"]["device_ring"]
    t0, t1 = _period(cfg)
    mer = ent.merchants
    pool = _risky_online(ent, 0.4)
    attackers = list(cfg["attacker_countries"])
    all_cards = _all_cards(ent)
    active = min(c["active_days"], cfg["days"]) * 86400.0
    out = []
    for r in range(c["rings"]):
        geo = _attacker_geo(cfg, attackers[rng.integers(len(attackers))])
        devices = [f"ring-{r:03d}-{d}" for d in range(c["devices_per_ring"])]
        ips = [ip_from_index("100.66", r * 16 + d) for d in range(c["devices_per_ring"])]
        n_cards = c["cards_min"] + rng.poisson(c["cards_extra_mean"])
        cards = _take(rng, all_cards, n_cards, "device_ring cards")
        start = rng.uniform(t0, max(t0, t1 - active))
        for card in cards:
            cid = ent.card_owner[card]
            n = 1 + rng.poisson(c["txns_per_card_mean"] - 1)
            times = np.sort(start + rng.uniform(0, active, n))
            for j, ts in enumerate(times):
                d = 0 if j == 0 else int(rng.integers(len(devices)))  # first use: the ring's main device
                m = mer.index[rng.choice(pool)]
                cents = np.exp(rng.normal(c["amount_mu"], c["amount_sigma"])) * 100
                out.append(
                    _event(ts, cid, card, m, mer.at[m, "mcc"], cents, "ecom", devices[d], ips[d], geo, "device_ring")
                )
    return out


def merchant_collusion(cfg: dict[str, Any], ent: Entities, rng: np.random.Generator) -> list[dict]:
    c = cfg["attacks"]["merchant_collusion"]
    t0, t1 = _period(cfg)
    mer = ent.merchants
    colluders = mer.index[mer["colluding"].to_numpy()]
    refund_max = min(48 * 3600.0, (t1 - t0) / 2)  # refunds stay inside the simulated period
    out = []
    for mi, m in enumerate(colluders):
        geo = {
            "country": mer.at[m, "country"],
            "region": mer.at[m, "region"],
            "lat": float(mer.at[m, "lat"]),
            "lon": float(mer.at[m, "lon"]),
        }
        for j in range(c["mule_cards_per_merchant"]):
            cid, card = f"mule-{mi:02d}-{j:03d}", f"card-mule-{mi:02d}-{j:03d}"
            device, ip = f"mdev-{mi:02d}-{j:03d}", ip_from_index("100.67", mi * 256 + j)
            n = 1 + rng.poisson(c["txns_per_card_mean"] - 1)
            times = np.sort(rng.uniform(t0, t1 - refund_max, n))
            base = np.exp(rng.normal(c["base_mu"], c["base_sigma"]))
            for t, ts in enumerate(times):
                cents = base * c["ramp"] ** t * 100
                out.append(
                    _event(ts, cid, card, m, mer.at[m, "mcc"], cents, "ecom", device, ip, geo, "merchant_collusion")
                )
                if rng.random() < c["refund_prob"]:
                    rts = ts + rng.uniform(min(3600.0, refund_max / 2), refund_max)
                    out.append(
                        _event(rts, cid, card, m, mer.at[m, "mcc"], cents, "refund", device, ip, geo, "merchant_collusion")
                    )
    return out


GENERATORS = {
    "card_testing": card_testing,
    "account_takeover": account_takeover,
    "device_ring": device_ring,
    "merchant_collusion": merchant_collusion,
}
