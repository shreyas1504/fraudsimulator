"""The seeded, in-process simulator: a stream of benign and attack agent sessions."""

from __future__ import annotations

import random
from collections.abc import Iterable, Iterator

from agentguard.sim.attacks import GENERATORS, VARIANTS
from agentguard.sim.benign import benign_session
from agentguard.sim.config import SimConfig, load_config
from agentguard.sim.session import Session, SessionBuilder
from agentguard.sim.world import World, derive_seed, hex_id


class Simulator:
    """``Simulator(config, seed).generate(n)`` -> list of ``Session``.

    The stream is stateful and deterministic: for a given seed, ``generate(100)`` twice gives
    the same sessions as ``generate(200)`` once. ``attack_type`` and ``variants`` select what
    to generate (X3 builds its splits this way); ``benign_only`` emits no attacks at all.
    """

    def __init__(self, config: SimConfig | None = None, seed: int | None = None):
        self.config = config or load_config()
        self.seed = self.config.seed if seed is None else int(seed)
        self.world = World(self.config, self.seed)
        self.rng = random.Random(int.from_bytes(derive_seed(self.seed, "stream"), "big"))
        self.clock = float(self.config.start_ts)
        self._types = list(self.config.attack_mix)
        self._weights = [self.config.attack_mix[t] for t in self._types]

    @property
    def users(self):
        return self.world.users

    @property
    def key_registry(self) -> dict[str, bytes]:
        """key_id -> raw Ed25519 public key, for every simulated user."""
        return self.world.key_registry

    def _check(self, attack_type: str | None, variants: Iterable[int] | None) -> tuple[int, ...]:
        if attack_type is not None and attack_type not in GENERATORS:
            raise ValueError(f"unknown attack type {attack_type!r}; known: {sorted(GENERATORS)}")
        vs = tuple(variants) if variants is not None else self.config.variants
        if not vs or any(v not in VARIANTS for v in vs):
            raise ValueError(f"variants must be a non-empty subset of {VARIANTS}, got {vs!r}")
        return vs

    def iter_sessions(
        self,
        n: int,
        *,
        attack_type: str | None = None,
        variants: Iterable[int] | None = None,
        benign_only: bool = False,
    ) -> Iterator[Session]:
        vs = self._check(attack_type, variants)
        rng, cfg = self.rng, self.config
        for _ in range(n):
            self.clock += rng.expovariate(1.0 / cfg.mean_interarrival_s)
            b = SessionBuilder(self.world, rng, f"s-{hex_id(rng)}", self.clock)
            if attack_type is not None:
                kind: str | None = attack_type
            elif benign_only or rng.random() >= cfg.attack_rate:
                kind = None
            else:
                kind = rng.choices(self._types, self._weights)[0]
            if kind is None:
                intent = benign_session(b)
                yield b.build(intent, None, None)
            else:
                variant = rng.choice(vs)
                intent = GENERATORS[kind](b, variant, cfg.attacks[kind])
                yield b.build(intent, kind, variant)

    def generate(self, n: int, **kw) -> list[Session]:
        return list(self.iter_sessions(n, **kw))
