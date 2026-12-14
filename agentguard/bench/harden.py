"""Hardening from evasions found on the development world only (X3 Method 5).

Two general steps, each applied only if the evidence supports it, never per example:

1. *Add the rule each evasion exploited*: every policy rule that ships disabled is tried alone
   on the dev evasions; it is enabled if it fires on at least ``min_share`` of them.
2. *Add the evidence to the behaviour model*: L4 is refitted on the development split plus the
   dev evasions, the three sources (benign, fraud, evasions) weighted equally.

The step-up threshold is then re-calibrated on the calibration split, so the friction budget
still holds for the hardened firewall.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from agentguard.layers.base import CheckContext
from agentguard.layers.l2_policy import PolicyLayer
from agentguard.layers.l4_behavior import BehaviorModel
from agentguard.state import MemoryStateStore


def check_context(intent, cart, context: Mapping[str, Any]) -> CheckContext:
    now = float(context["event_ts"])
    return CheckContext(intent, cart, dict(context), now, intent.hash(), cart.hash())


def disabled_rules(doc: Mapping[str, Any]) -> list[str]:
    return [r["id"] for r in doc["l2"]["rules"] if not r.get("enabled", True)]


def rule_fires(doc: Mapping[str, Any], rule_id: str, ctx: CheckContext) -> bool:
    """Does ``rule_id`` alone (every other rule off, empty state) fire on ``ctx``?"""
    one = copy.deepcopy(dict(doc))
    for r in one["l2"]["rules"]:
        r["enabled"] = r["id"] == rule_id
    res = PolicyLayer.from_policy(one).evaluate(ctx, MemoryStateStore())
    return res.floor is not None


def rule_shares(doc: Mapping[str, Any], evasions: Sequence[CheckContext]) -> dict[str, float]:
    if not evasions:
        return dict.fromkeys(disabled_rules(doc), 0.0)
    return {
        r: sum(rule_fires(doc, r, c) for c in evasions) / len(evasions) for r in disabled_rules(doc)
    }


def rules_to_enable(
    doc: Mapping[str, Any], evasions: Sequence[CheckContext], min_share: float
) -> list[str]:
    return [r for r, s in rule_shares(doc, evasions).items() if s >= min_share]


def refit_with_evasions(
    features: Sequence[Sequence[float]],
    labels: Sequence[int],
    evasion_features: Sequence[Sequence[float]],
) -> BehaviorModel:
    """L4 refitted on dev payments plus dev evasions (label 1), each source weighted equally."""
    X = np.asarray(features, dtype=float)
    y = np.asarray(labels, dtype=int)
    E = np.asarray(evasion_features, dtype=float).reshape(-1, X.shape[1])
    groups = [(y == 0), (y == 1)]
    w = np.zeros(len(y))
    sources = sum(1 for g in groups if g.any()) + (1 if len(E) else 0)
    total = len(y) + len(E)
    for g in groups:
        if g.any():
            w[g] = total / (sources * g.sum())
    Xa = np.vstack([X, E]) if len(E) else X
    ya = np.concatenate([y, np.ones(len(E), dtype=int)])
    wa = np.concatenate([w, np.full(len(E), total / (sources * len(E)))]) if len(E) else w
    return BehaviorModel().fit(Xa, ya, sample_weight=wa)
