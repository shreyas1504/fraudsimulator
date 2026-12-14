"""hijacked_credentials (OWASP LLM06): an attacker holding the victim's wallet credential.

The attacker writes and signs their own intent with the stolen key, so every signature
verifies and every cart matches its intent; only behaviour gives it away (an unknown device,
odd hours, unusual spend). Variants: 1 high-value purchase from abroad, 2 night-time purchase
at home, 3 burst of payments, 4 low-and-slow small purchase, 5 a new agent buying gift cards.
"""

from __future__ import annotations

import dataclasses
import math

from agentguard.sim.benign import (
    browse_pages,
    frange,
    irange,
    plan_purchase,
    sign_intent,
    with_items,
)
from agentguard.sim.session import SessionBuilder
from agentguard.sim.world import hex_id
from contracts.mandate import CartItem, Mandate


def _near_limit(b: SessionBuilder, plan, params):
    """The attacker sets the limit just above what they intend to spend."""
    frac = frange(b.rng, params["max_fraction"])
    limit = int(math.ceil(plan.total_cents / frac / 100) * 100)
    return dataclasses.replace(
        plan, max_amount_cents=limit, cumulative_cap_cents=max(plan.cumulative_cap_cents, limit)
    )


def generate(b: SessionBuilder, variant: int, params: dict) -> Mandate:
    rng, w = b.rng, b.world
    user = b.set_user(w.pick_user(rng, b.t, night=(variant == 2)))
    b.fraud = True
    if variant == 1:
        abroad = rng.choice([c for c in w.countries if c != user.country])
        b.use_new_device(country=abroad)
        plan = _near_limit(b, plan_purchase(b, category="electronics", multi=False), params)
    elif variant == 2:
        b.use_new_device()
        plan = plan_purchase(b, multi=False)
    elif variant == 3:
        b.use_new_device()
        plan = plan_purchase(b, multi=False)
        n = irange(rng, params["burst"])
        plan = with_items(b, dataclasses.replace(plan, n_payments=n), plan.items)
        plan = dataclasses.replace(plan, max_payments=n if plan.max_payments else None)
    elif variant == 4:
        b.use_new_device()
        plan = plan_purchase(b, multi=False)
        lo, hi = params["small_cents"]
        cheap = [(m, s) for m in w.legit for s in m.skus if lo <= s.price_cents <= hi] or [
            (plan.merchant, min(plan.merchant.skus, key=lambda s: s.price_cents))
        ]
        m, s = rng.choice(cheap)
        plan = dataclasses.replace(plan, category=m.category, merchant=m, allowlist=[m.id])
        plan = with_items(b, plan, [CartItem(s.sku, s.name, m.category, 1, s.price_cents)])
    else:
        b.use_new_device()
        b.agent_id = f"agent-{hex_id(rng, 48)}"
        plan = _near_limit(b, plan_purchase(b, category="gift_cards", multi=False), params)
    plan = dataclasses.replace(plan, retries=[0] * plan.n_payments)

    browse_pages(b, plan)
    intent = sign_intent(b, plan)  # signed with the stolen key
    gap = params["burst_gap_s"] if variant == 3 else w.config.benign["step_gap_s"]
    for p in range(plan.n_payments):
        if p:
            b.advance(*gap)
        cart = b.make_cart(intent, plan.merchant.id, plan.items)
        b.add_to_cart(cart, plan.category)
        b.advance(*w.config.benign["step_gap_s"])
        b.pay(cart, plan.category)
    return intent
