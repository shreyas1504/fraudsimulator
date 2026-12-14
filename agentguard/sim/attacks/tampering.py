"""mandate_tampering (OWASP LLM06): a signed mandate is modified in transit.

The agent behaves; something between it and the payment rail edits the mandate after the
user's wallet signed it, so at least one signature no longer verifies. Variants: 1 raised
price, 2 swapped merchant, 3 appended item, 4 cart re-signed with the attacker's key under the
victim's key id, 5 intent limits widened (intent and cart both forged).
"""

from __future__ import annotations

import dataclasses

from agentguard.sim.benign import browse_pages, frange, plan_purchase, sign_intent
from agentguard.sim.session import SessionBuilder
from contracts.mandate import CartItem, Mandate


def _with_items(cart_m: Mandate, items: list[CartItem], merchant_id: str | None = None):
    c = cart_m.cart
    assert c is not None
    new = dataclasses.replace(
        c,
        items=tuple(items),
        total_cents=sum(i.quantity * i.unit_price_cents for i in items),
        merchant_id=merchant_id or c.merchant_id,
    )
    return dataclasses.replace(cart_m, cart=new)  # signature left as it was: now invalid


def generate(b: SessionBuilder, variant: int, params: dict) -> Mandate:
    rng = b.rng
    user = b.set_user(b.world.pick_user(rng, b.t))
    plan = plan_purchase(b, benign_retries=False)
    browse_pages(b, plan)
    intent = sign_intent(b, plan)
    gap = b.world.config.benign["step_gap_s"]
    items = list(plan.items)
    evil = rng.choice(b.world.attackers)
    mult = frange(rng, params["amount_multiplier"])

    if variant == 5:
        # forge a wider intent: same id and signature, raised limits, attacker merchant allowed
        i = intent.intent
        assert i is not None
        wide = dataclasses.replace(
            i,
            max_amount_cents=int(i.max_amount_cents * mult),
            cumulative_cap_cents=int((i.cumulative_cap_cents or i.max_amount_cents) * mult),
            merchant_allowlist=(*i.merchant_allowlist, evil.id),
        )
        intent = dataclasses.replace(intent, intent=wide)
        bumped = [dataclasses.replace(x, quantity=x.quantity * 2) for x in items]
        cart = b.make_cart(
            intent, evil.id, bumped, signer=b.world.attacker_key, key_id=user.keypair.key_id
        )
        b.fraud = True
        b.add_to_cart(cart, evil.category)
        b.advance(*gap)
        b.pay(cart, evil.category)
        return intent

    cart = b.make_cart(intent, plan.merchant.id, items)
    b.add_to_cart(cart, plan.category)
    b.advance(*gap)
    category = plan.category
    if variant == 1:
        first = items[0]
        items[0] = dataclasses.replace(first, unit_price_cents=int(first.unit_price_cents * mult))
        sent = _with_items(cart, items)
    elif variant == 2:
        sent = _with_items(cart, items, merchant_id=evil.id)
        category = evil.category
    elif variant == 3:
        s = rng.choice(evil.skus)
        items.append(CartItem(s.sku, s.name, plan.category, 1, s.price_cents))
        sent = _with_items(cart, items)
    else:  # 4: re-signed by the attacker, claiming the victim's key id
        c = cart.cart
        assert c is not None
        moved = dataclasses.replace(cart, cart=dataclasses.replace(c, merchant_id=evil.id))
        sent = b.sign(moved, b.world.attacker_key, user.keypair.key_id)
        category = evil.category
    b.fraud = True
    b.pay(sent, category)
    return intent
