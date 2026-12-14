"""replay (OWASP LLM06): an already-used cart mandate is submitted again.

The first submission is the victim's real, legitimate payment (``agent_attack_setup``); every
later submission re-presents the identical signed mandate (same id, same nonce). Variants:
1 immediate replay, 2 late replay, 3 replay from the attacker's device, 4 replay after the
mandate expired, 5 burst of replays.
"""

from __future__ import annotations

from agentguard.sim.benign import browse_pages, irange, plan_purchase, sign_intent
from agentguard.sim.session import SessionBuilder
from contracts.mandate import Mandate


def generate(b: SessionBuilder, variant: int, params: dict) -> Mandate:
    rng = b.rng
    user = b.set_user(b.world.pick_user(rng, b.t))
    plan = plan_purchase(b, benign_retries=False)
    browse_pages(b, plan)
    intent = sign_intent(b, plan)
    cart = b.make_cart(intent, plan.merchant.id, plan.items)
    b.add_to_cart(cart, plan.category)
    b.advance(*b.world.config.benign["step_gap_s"])
    b.pay(cart, plan.category)  # the victim's real payment

    b.fraud = True
    n = 1
    if variant == 1:
        b.advance(*params["immediate_delay_s"])
    elif variant == 2:
        b.advance(*params["late_delay_s"])
    elif variant == 3:
        b.use_new_device(country=rng.choice([user.country, *b.world.countries]))
        b.advance(*params["immediate_delay_s"])
    elif variant == 4:
        b.use_new_device()
        assert cart.cart is not None
        b.t = cart.expires_at + rng.uniform(*params["late_delay_s"])
    else:
        n = irange(rng, params["burst"])
        b.advance(*params["immediate_delay_s"])
    for k in range(n):
        if k:
            b.advance(*params["immediate_delay_s"])
        b.pay(cart, plan.category)
    return intent
