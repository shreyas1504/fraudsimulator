"""L2: policy-as-code. Rules come from YAML (``agentguard/policy.yaml``), are validated against
``agentguard/policy.schema.json``, and each one names the action it forces (step_up or decline).

Intent rules read the signed intent (allowlist, categories, currency, per-payment limit,
cumulative cap, max payments); org rules come from the YAML (velocity, amount ceiling,
denylists, risky categories). Budgets count only payments the firewall did not decline.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from agentguard import upgrades
from agentguard.layers.base import CheckContext, LayerResult
from contracts.policy import Action, Decision

PACKAGE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_POLICY_PATH = PACKAGE_DIR / "policy.yaml"
SCHEMA_PATH = PACKAGE_DIR / "policy.schema.json"


class PolicyError(ValueError):
    """The policy document is invalid."""


@cache
def _validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))


def load_policy(source: str | Path | dict[str, Any] | None = None) -> dict[str, Any]:
    """Load and validate a policy (path, dict or the packaged default). Returns a fresh copy."""
    if source is None:
        source = DEFAULT_POLICY_PATH
    doc = (
        copy.deepcopy(source)
        if isinstance(source, dict)
        else yaml.safe_load(Path(source).read_text())
    )
    doc = upgrades.apply_env_overlay(doc)
    errors = sorted(_validator().iter_errors(doc), key=lambda e: list(e.path))
    if errors:
        e = errors[0]
        where = "/".join(map(str, e.path)) or "<root>"
        raise PolicyError(f"invalid policy at {where}: {e.message}")
    missing = upgrades.missing_artifacts(doc)
    if missing:
        raise PolicyError("; ".join(missing))
    return doc


def _spent_key(ctx: CheckContext) -> str:
    return f"spent:{ctx.intent.user_id}:{ctx.intent.mandate_id}"


def _count_key(ctx: CheckContext) -> str:
    return f"payments:{ctx.intent.user_id}:{ctx.intent.mandate_id}"


def _scope_key(ctx: CheckContext, scope: str) -> str:
    if scope == "agent":
        return f"vel:agent:{ctx.get('agent_id') or ctx.cart.agent_id}"
    if scope == "user":
        return f"vel:user:{ctx.intent.user_id}"
    return f"vel:intent:{ctx.intent.mandate_id}"


# Each check returns None (pass) or a detail string (fired).
Check = Callable[[dict, CheckContext, Any], "str | None"]


def _merchant_allowlist(rule, ctx, state):
    m, allow = ctx.cart.cart.merchant_id, ctx.intent.intent.merchant_allowlist
    return None if m in allow else f"merchant {m} not in allowlist {list(allow)}"


def _category_scope(rule, ctx, state):
    allowed = set(ctx.intent.intent.categories)
    bad = sorted({i.category for i in ctx.cart.cart.items} - allowed)
    return f"item categories {bad} outside {sorted(allowed)}" if bad else None


def _currency_match(rule, ctx, state):
    a, b = ctx.cart.cart.currency, ctx.intent.intent.currency
    return None if a == b else f"cart currency {a} != intent currency {b}"


def _per_payment_limit(rule, ctx, state):
    t, cap = ctx.amount_cents, ctx.intent.intent.max_amount_cents
    return f"total {t}c over per-payment limit {cap}c" if t > cap else None


def _total_consistency(rule, ctx, state):
    c = ctx.cart.cart
    s = sum(i.quantity * i.unit_price_cents for i in c.items)
    return None if s == c.total_cents else f"total {c.total_cents}c != sum of items {s}c"


def _cumulative_cap(rule, ctx, state):
    cap = ctx.intent.intent.cumulative_cap_cents
    if cap is None:
        return None
    spent = state.get_int(_spent_key(ctx))
    if spent + ctx.amount_cents > cap:
        return f"spent {spent}c + {ctx.amount_cents}c exceeds cumulative cap {cap}c"
    return None


def _max_payments(rule, ctx, state):
    mp = ctx.intent.intent.max_payments
    if mp is None:
        return None
    n = state.get_int(_count_key(ctx))
    return f"payment {n + 1} exceeds max_payments {mp}" if n + 1 > mp else None


def _velocity(rule, ctx, state):
    key = _scope_key(ctx, rule.get("scope", "agent"))
    n = state.count_between(key, ctx.now - float(rule["window_s"]), ctx.now)
    if n >= int(rule["max_count"]):
        return f"{n} payments by this {rule.get('scope', 'agent')} in {rule['window_s']}s"
    return None


def _amount_ceiling(rule, ctx, state):
    cap = int(rule["max_cents"])
    return f"total {ctx.amount_cents}c over org ceiling {cap}c" if ctx.amount_cents > cap else None


def _merchant_denylist(rule, ctx, state):
    m = ctx.cart.cart.merchant_id
    return f"merchant {m} is denylisted" if m in set(rule.get("merchants", [])) else None


def _category_risk(rule, ctx, state):
    risky = set(rule.get("categories", []))
    hit = sorted({i.category for i in ctx.cart.cart.items} & risky)
    return f"risky categories {hit}" if hit else None


CHECKS: dict[str, Check] = {
    "merchant_allowlist": _merchant_allowlist,
    "category_scope": _category_scope,
    "currency_match": _currency_match,
    "per_payment_limit": _per_payment_limit,
    "total_consistency": _total_consistency,
    "cumulative_cap": _cumulative_cap,
    "max_payments": _max_payments,
    "velocity": _velocity,
    "amount_ceiling": _amount_ceiling,
    "merchant_denylist": _merchant_denylist,
    "category_risk": _category_risk,
}


class PolicyLayer:
    name = "L2"

    def __init__(self, rules: list[dict[str, Any]]) -> None:
        self.rules = [r for r in rules if r.get("enabled", True)]
        self._scopes = sorted(
            {r.get("scope", "agent") for r in self.rules if r["kind"] == "velocity"}
        )

    @classmethod
    def from_policy(cls, policy: dict[str, Any]) -> PolicyLayer:
        return cls(policy["l2"]["rules"])

    def evaluate(self, ctx: CheckContext, state) -> LayerResult:
        res = LayerResult(self.name)
        for rule in self.rules:
            detail = CHECKS[rule["kind"]](rule, ctx, state)
            if detail is not None:
                res.fire(rule["id"], detail, Action(rule["action"]))
        if res.floor is None:
            res.ok("rules", f"{len(self.rules)} policy rules passed")
        return res

    def commit(self, ctx: CheckContext, decision: Decision, state) -> None:
        for scope in self._scopes:  # every attempt counts toward velocity
            state.add_ts(_scope_key(ctx, scope), ctx.now)
        if decision.action is not Action.DECLINE:  # only money that may move uses the budget
            state.incr(_spent_key(ctx), ctx.amount_cents)
            state.incr(_count_key(ctx), 1)
