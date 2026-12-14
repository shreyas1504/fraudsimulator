"""Benign behaviour: Poisson arrivals per customer, active hours, favourite merchants,
lognormal amounts by merchant category and customer spend level."""

from __future__ import annotations

from typing import Any

import numpy as np

from fraudlab.data.simulator.entities import Entities


def benign_events(cfg: dict[str, Any], ent: Entities, rng: np.random.Generator) -> list[dict]:
    beh, e_cfg = cfg["behavior"], cfg["entities"]
    cust, mer = ent.customers, ent.merchants
    days = cfg["days"]
    counts = rng.poisson(cust["daily_rate"].to_numpy() * days)
    ci = np.repeat(np.arange(len(cust)), counts)
    n = len(ci)

    day = rng.integers(0, days, n)
    hour = np.mod(cust["peak_hour"].to_numpy()[ci] + rng.normal(0, beh["active_hours_sd"], n), 24)
    ts = np.round(cfg["start_ts"] + day * 86400.0 + hour * 3600.0, 3)

    fav_pick = ent.favorites[ci, rng.integers(0, ent.favorites.shape[1], n)]
    random_pick = rng.integers(0, len(mer), n)
    mi = np.where(rng.random(n) < e_cfg["favorite_share"], fav_pick, random_pick)

    mcc = mer["mcc"].to_numpy()[mi]
    cats = cfg["merchant_categories"]
    mu = np.array([cats[m]["amount_mu"] for m in mcc])
    sigma = np.array([cats[m]["amount_sigma"] for m in mcc])
    log_amount = mu + cust["log_spend"].to_numpy()[ci] + sigma * rng.standard_normal(n)
    cents = np.maximum(1, np.round(np.exp(log_amount) * 100)).astype(int)
    ecom = rng.random(n) < mer["p_ecom"].to_numpy()[mi]
    dev_u, card_u = rng.random(n), rng.random(n)

    c_ids = cust.index.to_numpy()
    m_ids = mer.index.to_numpy()
    c_geo = cust[["country", "region", "lat", "lon"]].to_numpy()
    m_geo = mer[["country", "region", "lat", "lon"]].to_numpy()
    c_ip, m_ip = cust["home_ip"].to_numpy(), mer["ip"].to_numpy()
    out = []
    for j in range(n):
        c, m = ci[j], mi[j]
        cid, mid = c_ids[c], m_ids[m]
        devs, cards = ent.customer_devices[cid], ent.customer_cards[cid]
        g = c_geo[c] if ecom[j] else m_geo[m]
        out.append(
            {
                "event_ts": float(ts[j]),
                "customer_id": cid,
                "card_id": cards[int(card_u[j] * len(cards))],
                "merchant_id": mid,
                "merchant_category": mcc[j],
                "amount_cents": int(cents[j]),
                "channel": "ecom" if ecom[j] else "pos",
                "device_id": devs[int(dev_u[j] * len(devs))] if ecom[j] else f"pos-{mid}",
                "ip": c_ip[c] if ecom[j] else m_ip[m],
                "geo": {
                    "country": str(g[0]),
                    "region": str(g[1]),
                    "lat": float(g[2]),
                    "lon": float(g[3]),
                },
                "ground_truth": {"is_fraud": False, "scenario": "benign"},
            }
        )
    return out
