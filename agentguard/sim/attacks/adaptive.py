"""Search-based adaptive attacker (X3): random search over an attack's parameter space.

The attacker may choose any variant (1..5) and any value inside the ranges the attack declares
in ``configs/agentguard/sim.yaml`` (a ``[lo, hi]`` pair, or a ``min_x`` / ``max_x`` pair). It
cannot step outside them, and every firewall check it makes counts against its query budget.
An *episode* is one attack goal: the attacker keeps generating candidate sessions and submitting
their payments until a fraudulent payment is approved (the goal is achieved) or the budget is
spent. Recording the query at which an episode first succeeds gives the whole
evasion-vs-budget curve from one run, and makes it non-decreasing in the budget by construction.

No model, network or API key is involved. An LLM-driven variant would only replay cached
outputs from ``configs/agentguard/llm_cache/``; it is optional and off by default.
"""

from __future__ import annotations

import copy
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from agentguard.firewall import Firewall, context_from_event
from agentguard.sim.attacks import GENERATORS, VARIANTS
from agentguard.sim.session import Session, SessionBuilder
from agentguard.sim.world import hex_id
from contracts.policy import Action


@dataclass(frozen=True)
class Dim:
    """One searchable parameter: ``[lo, hi]`` (``pair``) or ``min_<name>`` / ``max_<name>``."""

    name: str
    lo: float
    hi: float
    integer: bool
    kind: str  # "pair" | "minmax"


def _num(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool)


def param_space(params: Mapping[str, Any]) -> tuple[Dim, ...]:
    dims: list[Dim] = []
    for k, v in sorted(params.items()):
        if isinstance(v, list | tuple) and len(v) == 2 and all(map(_num, v)):
            ints = all(isinstance(x, int) for x in v)
            dims.append(Dim(k, float(v[0]), float(v[1]), ints, "pair"))
        elif k.startswith("min_") and f"max_{k[4:]}" in params:
            lo, hi = v, params[f"max_{k[4:]}"]
            ints = isinstance(lo, int) and isinstance(hi, int)
            dims.append(Dim(k[4:], float(lo), float(hi), ints, "minmax"))
    return tuple(dims)


@dataclass(frozen=True)
class Candidate:
    variant: int
    values: tuple[tuple[str, float], ...]

    def params(self, base: Mapping[str, Any], space: Sequence[Dim]) -> dict[str, Any]:
        out = copy.deepcopy(dict(base))
        kinds = {d.name: d.kind for d in space}
        for name, v in self.values:
            if kinds[name] == "pair":
                out[name] = [v, v]
            else:
                out[f"min_{name}"] = out[f"max_{name}"] = v
        return out


def sample(space: Sequence[Dim], rng: random.Random, variants: Sequence[int] = VARIANTS):
    variant = rng.choice(list(variants))
    values = []
    for d in space:
        v = rng.randint(int(d.lo), int(d.hi)) if d.integer else rng.uniform(d.lo, d.hi)
        values.append((d.name, v))
    return Candidate(variant, tuple(values))


def within(space: Sequence[Dim], c: Candidate) -> bool:
    """True if the candidate stays inside the declared space (the attacker's constraint)."""
    dims = {d.name: d for d in space}
    if c.variant not in VARIANTS or set(dict(c.values)) != set(dims):
        return False
    for name, v in c.values:
        d = dims[name]
        if not d.lo <= v <= d.hi or (d.integer and int(v) != v):
            return False
    return True


def attack_session(sim, kind: str, c: Candidate, params: Mapping[str, Any], rng) -> Session:
    """One candidate session in ``sim``'s world, starting after the world's clock."""
    sim.clock += rng.expovariate(1.0 / sim.config.mean_interarrival_s)
    b = SessionBuilder(sim.world, rng, f"adv-{hex_id(rng)}", sim.clock)
    intent = GENERATORS[kind](b, c.variant, dict(params))
    s = b.build(intent, kind, c.variant)
    sim.clock = max([sim.clock, *(float(e.event_ts) for e in s.events)])
    return s


@dataclass
class Episode:
    attack_type: str
    first_success: int | None  # query index (1-based) of the first approved fraudulent payment
    queries: int
    candidates: int
    success: dict[str, Any] | None = None  # the evading payment, for hardening on dev only


def run_episode(
    fw: Firewall,
    sim,
    kind: str,
    base_params: Mapping[str, Any],
    budget: int,
    rng: random.Random,
    *,
    variants: Sequence[int] = VARIANTS,
    on_check=None,
) -> Episode:
    space = param_space(base_params)
    q = n = 0
    while q < budget:
        c = sample(space, rng, variants)
        n += 1
        s = attack_session(sim, kind, c, c.params(base_params, space), rng)
        for sub in s.submissions:
            if q >= budget:
                break
            ctx = context_from_event(sub.observed_event(), s.observations)
            d = fw.check(s.intent, sub.cart, ctx)
            q += 1
            if on_check is not None:
                on_check(s, sub, ctx, d)
            if sub.event.ground_truth["is_fraud"] and d.action is Action.APPROVE:
                hit = {"session": s, "submission": sub, "context": ctx, "candidate": c}
                return Episode(kind, q, q, n, hit)
    return Episode(kind, None, q, n)


def evasion_curve(episodes: Iterable[Episode], budgets: Sequence[int]) -> dict[int, float]:
    eps = list(episodes)
    if not eps:
        return dict.fromkeys(budgets, 0.0)
    return {
        b: sum(e.first_success is not None and e.first_success <= b for e in eps) / len(eps)
        for b in budgets
    }
