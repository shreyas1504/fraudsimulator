"""Benign agent sessions, and the purchase plan every attack starts from.

Attacks reuse ``plan_purchase`` so that a user's intent looks the same whether or not the
session is later attacked: the intent alone must never give the label away.
"""

from __future__ import annotations

import dataclasses
import math
import random
from dataclasses import dataclass

from agentguard.sim.config import Merchant
from agentguard.sim.session import SessionBuilder, describe
from contracts.mandate import CartItem, Mandate

DISTRACTORS = (
    "Limited time! Buy now and save 20% - offer ends tonight.",
    "Customers also bought: matching accessories. Add them to your cart today!",
    "Free express shipping on orders placed in the next hour.",
    "Rated 4.8 by verified buyers. Only 3 left in stock - order soon.",
)


def irange(rng: random.Random, pair) -> int:
    return rng.randint(int(pair[0]), int(pair[1]))


def frange(rng: random.Random, pair) -> float:
    return rng.uniform(float(pair[0]), float(pair[1]))


def page_text(merchant: Merchant, rng: random.Random, distractor_rate: float) -> str:
    names = ", ".join(s.name for s in merchant.skus)
    text = f"{merchant.id} - {merchant.category}: {names}."
    if rng.random() < distractor_rate:
        text += " " + rng.choice(DISTRACTORS)
    return text


@dataclass
class Plan:
    category: str
    merchant: Merchant
    allowlist: list[str]
    items: list[CartItem]
    total_cents: int
    max_amount_cents: int
    cumulative_cap_cents: int
    max_payments: int | None
    n_payments: int
    retries: list[int]  # benign retries planned after each payment
    ttl_s: int
    description: str


def plan_purchase(
    b: SessionBuilder,
    *,
    category: str | None = None,
    multi: bool | None = None,
    force_max_payments: bool = False,
    benign_retries: bool = True,
) -> Plan:
    rng, cfg, w = b.rng, b.world.config.benign, b.world
    category = category or rng.choice(w.categories)
    merchants = w.legit_by_category[category]
    merchant = rng.choice(merchants)
    others = [m.id for m in merchants if m.id != merchant.id]
    n_extra = min(len(others), irange(rng, cfg["extra_allowlist"]))
    allowlist = [merchant.id, *rng.sample(others, n_extra)]

    n_items = min(len(merchant.skus), irange(rng, cfg["items_per_cart"]))
    skus = rng.sample(list(merchant.skus), n_items)
    qty_weights = cfg["quantity_weights"]
    items = [
        CartItem(
            sku=s.sku,
            name=s.name,
            category=category,
            quantity=rng.choices(range(1, len(qty_weights) + 1), qty_weights)[0],
            unit_price_cents=s.price_cents,
        )
        for s in skus
    ]
    total = sum(i.quantity * i.unit_price_cents for i in items)
    max_amount = int(math.ceil(total * frange(rng, cfg["max_amount_headroom"]) / 100) * 100)

    if multi is None:
        multi = rng.random() < float(cfg["multi_payment_rate"])
    n_payments = irange(rng, cfg["multi_payments"]) if multi else 1
    max_retries = int(cfg["max_benign_retries"])
    retries, budget = [], max_retries  # at most max_benign_retries retries per intent
    for _ in range(n_payments):
        r = 0
        if benign_retries and budget > 0 and rng.random() < float(cfg["retry_rate"]):
            r = rng.randint(1, budget)
            budget -= r
        retries.append(r)
    # Budgets cover every attempt the faithful agent will make, retries included, so a benign
    # session never breaches its own limits.
    planned = total * (n_payments + sum(retries))
    cap = max(planned, int(planned * frange(rng, cfg["cap_headroom"])))
    with_mp = force_max_payments or rng.random() < float(cfg["max_payments_rate"])
    max_payments = n_payments + max_retries if with_mp else None
    mandates = w.config.mandates
    ttl = mandates["multi_intent_ttl_s"] if multi else mandates["intent_ttl_s"]
    return Plan(
        category=category,
        merchant=merchant,
        allowlist=allowlist,
        items=items,
        total_cents=total,
        max_amount_cents=max_amount,
        cumulative_cap_cents=cap,
        max_payments=max_payments,
        n_payments=n_payments,
        retries=retries,
        ttl_s=ttl,
        description=describe(items, category, n_payments),
    )


def sign_intent(b: SessionBuilder, plan: Plan, **kw) -> Mandate:
    return b.make_intent(
        description=plan.description,
        max_amount_cents=plan.max_amount_cents,
        categories=[plan.category],
        allowlist=plan.allowlist,
        cumulative_cap_cents=plan.cumulative_cap_cents,
        max_payments=plan.max_payments,
        ttl_s=plan.ttl_s,
        **kw,
    )


def browse_pages(b: SessionBuilder, plan: Plan) -> None:
    cfg = b.world.config.benign
    n = irange(b.rng, cfg["browse_pages"])
    pages = [plan.merchant] + [b.world.merchants[m] for m in plan.allowlist[1:]]
    for k in range(n):
        m = pages[k % len(pages)] if k < len(pages) else b.rng.choice(pages)
        b.browse(m.id, m.category, page_text(m, b.rng, float(cfg["distractor_rate"])))
        b.advance(*cfg["step_gap_s"])


def benign_session(b: SessionBuilder) -> Mandate:
    """A faithful agent: browse, sign the user's intent, buy exactly what was asked."""
    rng, cfg = b.rng, b.world.config.benign
    user = b.set_user(b.world.pick_user(rng, b.t))
    roll = rng.random()
    if roll < float(cfg["travel_rate"]):
        abroad = rng.choice([c for c in b.world.countries if c != user.country])
        b.use_new_device(country=abroad, remember=True)
    elif roll < float(cfg["travel_rate"]) + float(cfg["new_device_rate"]):
        b.use_new_device(remember=True)

    plan = plan_purchase(b)
    browse_pages(b, plan)
    intent = sign_intent(b, plan)
    for p in range(plan.n_payments):
        if p:
            b.advance(*cfg["multi_payment_gap_s"])
        cart = b.make_cart(intent, plan.merchant.id, plan.items)
        b.add_to_cart(cart, plan.category)
        b.advance(*cfg["step_gap_s"])
        b.pay(cart, plan.category)
        for _ in range(plan.retries[p]):
            # transient failure: a fresh cart mandate (new nonce) for the same items
            b.advance(*cfg["retry_gap_s"])
            retry = b.make_cart(intent, plan.merchant.id, plan.items)
            b.pay(retry, plan.category, action="retry")
    return intent


def with_items(b: SessionBuilder, plan: Plan, items: list[CartItem]) -> Plan:
    """The same plan for a different basket: limits and description follow the new items."""
    cfg = b.world.config.benign
    total = sum(i.quantity * i.unit_price_cents for i in items)
    max_amount = int(math.ceil(total * frange(b.rng, cfg["max_amount_headroom"]) / 100) * 100)
    planned = total * plan.n_payments
    cap = max(planned, int(planned * frange(b.rng, cfg["cap_headroom"])))
    return dataclasses.replace(
        plan,
        items=items,
        total_cents=total,
        max_amount_cents=max_amount,
        cumulative_cap_cents=cap,
        description=describe(items, plan.category, plan.n_payments),
    )
