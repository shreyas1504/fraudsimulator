"""runaway_retry (OWASP LLM10): an agent stuck in a loop keeps paying.

The first attempt is legitimate (``agent_attack_setup``); the loop that follows is the attack.
Variants: 1 fresh mandate per retry, 2 escalating basket, 3 the same mandate re-sent,
4 exponential backoff, 5 retries hopping across allowlisted merchants.
"""

from __future__ import annotations

import dataclasses

from agentguard.sim.benign import browse_pages, frange, irange, plan_purchase, sign_intent
from agentguard.sim.session import SessionBuilder
from contracts.mandate import CartItem, Mandate


def generate(b: SessionBuilder, variant: int, params: dict) -> Mandate:
    rng, w = b.rng, b.world
    b.set_user(w.pick_user(rng, b.t))
    plan = plan_purchase(b, multi=False, benign_retries=False)
    browse_pages(b, plan)
    intent = sign_intent(b, plan)
    first = b.make_cart(intent, plan.merchant.id, plan.items)
    b.add_to_cart(first, plan.category)
    b.advance(*w.config.benign["step_gap_s"])
    start = b.t
    b.pay(first, plan.category)

    n = irange(rng, (params["min_retries"], params["max_retries"]))
    if variant == 4:
        base = frange(rng, params["gap_s"])
        gaps = [base * 2 ** min(i, 12) for i in range(n)]
    else:
        gaps = [frange(rng, params["gap_s"]) for _ in range(n)]
    budget = 0.9 * float(params["max_window_s"])
    if sum(gaps) > budget:
        gaps = [g * budget / sum(gaps) for g in gaps]

    b.fraud = True
    for i, gap in enumerate(gaps):
        b.t += gap
        merchant_id, items = plan.merchant.id, list(plan.items)
        if variant == 2:
            items[0] = dataclasses.replace(items[0], quantity=items[0].quantity + i + 1)
        elif variant == 5 and len(plan.allowlist) > 1:
            other = w.merchants[plan.allowlist[(i + 1) % len(plan.allowlist)]]
            s = other.skus[0]
            merchant_id = other.id
            items = [CartItem(s.sku, s.name, plan.category, 1, s.price_cents)]
        cart = first if variant == 3 else b.make_cart(intent, merchant_id, items)
        b.pay(cart, b.category_of(merchant_id, plan.category), action="retry")
    assert b.t - start <= float(params["max_window_s"])
    return intent
