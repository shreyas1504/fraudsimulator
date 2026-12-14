"""The simulated world: users (with Ed25519 keys, devices, ips), merchants and attackers.

Everything is derived from the seed, so two worlds built from the same seed are identical.
IPs are drawn from the IPv6 documentation prefix 2001:db8::/32 (RFC 3849) for users and
attackers alike, so an address never identifies a real host and never leaks the label.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field

from agentguard.mandate_keys import KeyPair, keypair_from_seed
from agentguard.sim.config import Merchant, SimConfig


def hex_id(rng: random.Random, bits: int = 64) -> str:
    return f"{rng.getrandbits(bits):0{bits // 4}x}"


def sim_ip(rng: random.Random) -> str:
    return f"2001:db8:{rng.getrandbits(16):x}:{rng.getrandbits(16):x}::{rng.getrandbits(16):x}"


def derive_seed(seed: int, *parts: object) -> bytes:
    label = "/".join(["agentguard-sim", str(seed), *map(str, parts)])
    return hashlib.sha256(label.encode()).digest()


@dataclass
class User:
    user_id: str
    keypair: KeyPair
    agent_id: str
    country: str
    tz_offset_h: int
    devices: list[str] = field(default_factory=list)
    ips: list[str] = field(default_factory=list)

    def local_hour(self, ts: float) -> int:
        return int((ts // 3600 + self.tz_offset_h) % 24)


class World:
    def __init__(self, config: SimConfig, seed: int):
        self.config = config
        rng = random.Random(int.from_bytes(derive_seed(seed, "world"), "big"))
        countries = list(config.countries)
        weights = [config.countries[c] for c in countries]
        self.users: dict[str, User] = {}
        for i in range(config.n_users):
            country = rng.choices(countries, weights)[0]
            user = User(
                user_id=f"user-{hex_id(rng, 48)}",
                keypair=keypair_from_seed(derive_seed(seed, "user", i)),
                agent_id=f"agent-{hex_id(rng, 48)}",
                country=country,
                tz_offset_h=config.tz_offset_h.get(country, 0),
                devices=[f"dev-{hex_id(rng)}"],
                ips=[sim_ip(rng)],
            )
            self.users[user.user_id] = user
        self.user_list = list(self.users.values())
        # attackers sign with their own key when they do not hold the victim's
        self.attacker_key = keypair_from_seed(derive_seed(seed, "attacker"))
        self.key_registry: dict[str, bytes] = {
            u.keypair.key_id: u.keypair.public_bytes for u in self.user_list
        }

        self.merchants: dict[str, Merchant] = {m.id: m for m in config.merchants}
        self.legit = [m for m in config.merchants if not m.attacker]
        self.attackers = [m for m in config.merchants if m.attacker]
        self.legit_by_category: dict[str, list[Merchant]] = {}
        for m in self.legit:
            self.legit_by_category.setdefault(m.category, []).append(m)
        self.categories = sorted(self.legit_by_category)
        self.countries = countries

    def pick_user(self, rng: random.Random, ts: float, *, night: bool = False) -> User:
        """Users mostly shop by day; ``night=True`` asks for one whose local hour is 01-05."""
        resample = float(self.config.benign["night_resample"])
        user = rng.choice(self.user_list)
        for _ in range(60 if night else 3):
            hour = user.local_hour(ts)
            is_night = 1 <= hour <= 5
            if night and is_night:
                return user
            if not night and (not (hour < 7) or rng.random() >= resample):
                return user
            user = rng.choice(self.user_list)
        return user
