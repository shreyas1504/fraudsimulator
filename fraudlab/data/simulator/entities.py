"""Entities: customers (spend profile, home geo, active hours), cards, devices, merchants."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd


def ip_from_index(prefix: str, idx: int) -> str:
    """A unique private-range address per index: ``prefix`` is the first one or two octets."""
    octets = prefix.split(".")
    if len(octets) == 1:
        return f"{octets[0]}.{(idx >> 16) & 255}.{(idx >> 8) & 255}.{idx & 255}"
    return f"{octets[0]}.{octets[1]}.{(idx >> 8) & 255}.{idx & 255}"


@dataclass
class Entities:
    customers: pd.DataFrame  # index customer_id
    merchants: pd.DataFrame  # index merchant_id
    customer_cards: dict[str, list[str]]
    customer_devices: dict[str, list[str]]
    favorites: np.ndarray  # (n_customers, favorites_per_customer) merchant row positions
    card_owner: dict[str, str] = field(default_factory=dict)

    def merchants_where(self, mask: Any) -> np.ndarray:
        return self.merchants.index.to_numpy()[np.asarray(mask)]


def _geo(cfg: dict[str, Any], countries: np.ndarray, rng: np.random.Generator):
    n_regions = cfg["entities"]["regions_per_country"]
    region = rng.integers(1, n_regions + 1, size=len(countries))
    lat0 = np.array([cfg["countries"][c]["lat"] for c in countries])
    lon0 = np.array([cfg["countries"][c]["lon"] for c in countries])
    lat = lat0 + (region - (n_regions + 1) / 2) * 1.5 + rng.normal(0, 0.3, len(countries))
    lon = lon0 + (region - (n_regions + 1) / 2) * 2.0 + rng.normal(0, 0.3, len(countries))
    return region, np.round(lat, 4), np.round(lon, 4)


def build_entities(
    cfg: dict[str, Any], rng: np.random.Generator, collusion_rng: np.random.Generator
) -> Entities:
    ent, beh = cfg["entities"], cfg["behavior"]
    codes = list(cfg["countries"])
    cw = np.array([cfg["countries"][c]["weight"] for c in codes], dtype=float)
    mccs = list(cfg["merchant_categories"])
    mw = np.array([cfg["merchant_categories"][m]["weight"] for m in mccs], dtype=float)

    n_c = ent["n_customers"]
    ids = np.array([f"cus-{i:06d}" for i in range(n_c)])
    country = rng.choice(codes, size=n_c, p=cw / cw.sum())
    region, lat, lon = _geo(cfg, country, rng)
    lo, hi = beh["peak_hour_range"]
    customers = pd.DataFrame(
        {
            "country": country,
            "region": [f"{c}-R{r}" for c, r in zip(country, region, strict=True)],
            "lat": lat,
            "lon": lon,
            "peak_hour": rng.uniform(lo, hi, n_c),
            "daily_rate": rng.gamma(beh["rate_shape"], beh["rate_scale"], n_c),
            "log_spend": rng.normal(0.0, beh["customer_spend_sigma"], n_c),
            "home_ip": [ip_from_index("10", i) for i in range(n_c)],
        },
        index=pd.Index(ids, name="customer_id"),
    )

    dmin, dmax = ent["devices_per_customer"]
    cmin, cmax = ent["cards_per_customer"]
    n_dev = rng.integers(dmin, dmax + 1, n_c)
    n_card = rng.integers(cmin, cmax + 1, n_c)
    devices: dict[str, list[str]] = {}
    cards: dict[str, list[str]] = {}
    owner: dict[str, str] = {}
    d = k = 0
    for cid, nd, nk in zip(ids, n_dev, n_card, strict=True):
        devices[cid] = [f"dev-{d + j:07d}" for j in range(nd)]
        cards[cid] = [f"card-{k + j:07d}" for j in range(nk)]
        for card in cards[cid]:
            owner[card] = cid
        d += nd
        k += nk

    n_m = ent["n_merchants"]
    m_ids = np.array([f"mer-{i:05d}" for i in range(n_m)])
    m_country = rng.choice(codes, size=n_m, p=cw / cw.sum())
    m_region, m_lat, m_lon = _geo(cfg, m_country, rng)
    m_mcc = rng.choice(mccs, size=n_m, p=mw / mw.sum())
    merchants = pd.DataFrame(
        {
            "mcc": m_mcc,
            "country": m_country,
            "region": [f"{c}-R{r}" for c, r in zip(m_country, m_region, strict=True)],
            "lat": m_lat,
            "lon": m_lon,
            "risk": [cfg["merchant_categories"][m]["risk"] for m in m_mcc],
            "p_ecom": [cfg["merchant_categories"][m]["p_ecom"] for m in m_mcc],
            "popularity": rng.lognormal(0.0, 1.0, n_m),
            "ip": [ip_from_index("172.16", i) for i in range(n_m)],
            "colluding": False,
        },
        index=pd.Index(m_ids, name="merchant_id"),
    )

    k_fav = ent["favorites_per_customer"]
    favorites = np.empty((n_c, k_fav), dtype=int)
    by_country = {c: np.flatnonzero(m_country == c) for c in codes}
    pop = merchants["popularity"].to_numpy()
    for i, c in enumerate(country):
        pool = by_country[c] if len(by_country[c]) >= k_fav else np.arange(n_m)
        p = pop[pool] / pop[pool].sum()
        favorites[i] = rng.choice(pool, size=k_fav, replace=False, p=p)

    # Colluders come from their own random stream so the attack config never moves benign data.
    n_col = cfg["attacks"]["merchant_collusion"]["merchants"]
    online = np.flatnonzero(merchants["p_ecom"].to_numpy() >= 0.5)
    if n_col > len(online):
        raise ValueError(f"merchant_collusion.merchants={n_col} exceeds {len(online)} online merchants")
    chosen = collusion_rng.choice(online, size=n_col, replace=False)
    merchants.iloc[chosen, merchants.columns.get_loc("colluding")] = True

    return Entities(customers, merchants, cards, devices, favorites, owner)
