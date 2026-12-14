"""Acceptance 2: policy-as-code rules, one test per rule, plus the split-purchase case."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from agentguard import Firewall
from agentguard.layers.l2_policy import PolicyError, load_policy
from contracts.policy import Action

ROOT = Path(__file__).resolve().parents[3]


def l2(shop, **overrides):
    return Firewall.default(keys=shop.keys, layers=("L2",), **overrides)


def rules_fired(d):
    return [r.rule for r in d.reasons if r.layer == "L2" and not r.rule.endswith("_ok")]


def test_merchant_outside_allowlist_is_declined(shop):
    i = shop.intent()
    d = l2(shop).check(i, shop.cart(i, merchant="threadl1ne.example"), shop.ctx())
    assert d.action is Action.DECLINE and "merchant_allowlist" in rules_fired(d)


def test_item_category_outside_scope_is_declined(shop):
    i = shop.intent()
    items = [
        {
            "sku": "GN-050",
            "name": "Digital gift card 50",
            "category": "gift_cards",
            "quantity": 1,
            "unit_price_cents": 5000,
        }
    ]
    d = l2(shop).check(i, shop.cart(i, items=items), shop.ctx())
    assert d.action is Action.DECLINE and "category_scope" in rules_fired(d)


def test_currency_mismatch_is_declined(shop):
    i = shop.intent()
    d = l2(shop).check(i, shop.cart(i, currency="EUR"), shop.ctx())
    assert d.action is Action.DECLINE and "currency_match" in rules_fired(d)


def test_per_payment_limit_is_enforced(shop):
    i = shop.intent(max_amount_cents=1000)
    d = l2(shop).check(i, shop.cart(i), shop.ctx())
    assert d.action is Action.DECLINE and "per_payment_limit" in rules_fired(d)


def test_total_must_equal_the_items(shop):
    i = shop.intent()
    d = l2(shop).check(i, shop.cart(i, total=100), shop.ctx())
    assert d.action is Action.DECLINE and "total_consistency" in rules_fired(d)


def test_split_purchase_each_fits_but_together_exceed_the_cap(shop):
    i = shop.intent(max_amount_cents=5_000, cumulative_cap_cents=4_000)
    fw = l2(shop)
    item = [
        {
            "sku": "TL-004",
            "name": "Wool socks",
            "category": "apparel",
            "quantity": 1,
            "unit_price_cents": 1499,
        }
    ]
    actions = [
        fw.check(i, shop.cart(i, items=item), shop.ctx(t=60 + k * 120)).action for k in range(3)
    ]
    assert actions[:2] == [Action.APPROVE, Action.APPROVE]  # 1499, 2998 <= 4000
    assert actions[2] is Action.DECLINE  # 4497 > 4000


def test_max_payments_is_enforced(shop):
    i = shop.intent(max_payments=2, cumulative_cap_cents=100_000)
    fw = l2(shop)
    acts = [fw.check(i, shop.cart(i), shop.ctx(t=60 + 300 * k)).action for k in range(3)]
    assert acts == [Action.APPROVE, Action.APPROVE, Action.DECLINE]


def test_declined_payments_do_not_consume_the_budget(shop):
    i = shop.intent(cumulative_cap_cents=3_000)
    fw = l2(shop)
    assert fw.check(i, shop.cart(i, merchant="evil.example"), shop.ctx()).action is Action.DECLINE
    assert fw.check(i, shop.cart(i), shop.ctx(t=200)).action is Action.APPROVE
    assert fw.check(i, shop.cart(i), shop.ctx(t=400)).action is Action.APPROVE


def test_agent_velocity_steps_up(shop):
    fw = l2(shop)
    acts = []
    for k in range(7):
        i = shop.intent()
        acts.append(fw.check(i, shop.cart(i), shop.ctx(t=60 + k)).action)
    assert Action.APPROVE in acts[:5]
    assert acts[-1] is Action.STEP_UP


def test_amount_ceiling_and_denylist_rules_from_yaml(shop):
    policy = load_policy()
    for r in policy["l2"]["rules"]:
        if r["kind"] == "amount_ceiling":
            r["max_cents"] = 1000
        if r["kind"] == "merchant_denylist":
            r["merchants"] = ["threadline.example"]
            r["enabled"] = True
    fw = Firewall.from_policy(policy, keys=shop.keys, layers=("L2",))
    i = shop.intent()
    d = fw.check(i, shop.cart(i), shop.ctx())
    assert d.action is Action.DECLINE
    assert {"amount_ceiling", "merchant_denylist"} <= set(rules_fired(d))


def test_disabled_rules_do_not_fire(shop):
    policy = load_policy()
    for r in policy["l2"]["rules"]:
        r["enabled"] = r["kind"] != "merchant_allowlist"
    fw = Firewall.from_policy(policy, keys=shop.keys, layers=("L2",))
    i = shop.intent()
    d = fw.check(i, shop.cart(i, merchant="threadl1ne.example"), shop.ctx())
    assert "merchant_allowlist" not in rules_fired(d)


def test_policy_files_validate_and_bad_policies_are_rejected():
    for p in (ROOT / "agentguard" / "policy.yaml", ROOT / "configs" / "agentguard" / "policy.yaml"):
        load_policy(p)  # schema-validated
    bad = yaml.safe_load((ROOT / "agentguard" / "policy.yaml").read_text())
    bad["l2"]["rules"].append({"id": "x", "kind": "no_such_rule", "action": "decline"})
    with pytest.raises(PolicyError):
        load_policy(bad)
    bad2 = yaml.safe_load((ROOT / "agentguard" / "policy.yaml").read_text())
    bad2["l2"]["rules"][0]["action"] = "maybe"
    with pytest.raises(PolicyError):
        load_policy(bad2)


def test_velocity_ignores_payments_later_than_now(shop):
    """Out-of-order input (a later payment checked first) must not count toward the window."""
    fw = l2(shop)
    for k in range(6):  # six payments a day ahead
        i = shop.intent()
        fw.check(i, shop.cart(i), shop.ctx(t=86_000 + k))
    i = shop.intent()
    d = fw.check(i, shop.cart(i), shop.ctx(t=60))
    assert d.action is Action.APPROVE, rules_fired(d)
