"""Adaptive attacker: budget and constraints (property tests), monotone curves, hardening,
and no network or API key anywhere."""

from __future__ import annotations

import random
import subprocess
import sys
from types import SimpleNamespace

from hypothesis import given, settings
from hypothesis import strategies as st

from agentguard.bench.harden import (
    check_context,
    disabled_rules,
    refit_with_evasions,
    rule_fires,
    rule_shares,
    rules_to_enable,
)
from agentguard.layers.l2_policy import load_policy
from agentguard.sim import Simulator, load_config
from agentguard.sim.attacks.adaptive import (
    Candidate,
    Episode,
    evasion_curve,
    param_space,
    run_episode,
    sample,
    within,
)
from contracts.events import ATTACK_TYPES
from contracts.policy import Action

SIM_CFG = load_config()


class Stub:
    """A firewall that gives one fixed answer and counts the checks it was asked for."""

    def __init__(self, action: Action):
        self.action, self.calls = action, 0

    def check(self, intent, cart, context):
        self.calls += 1
        return SimpleNamespace(action=self.action)


@settings(max_examples=60, deadline=None)
@given(st.sampled_from(ATTACK_TYPES), st.integers(0, 10**6))
def test_candidates_stay_inside_the_declared_space(kind, seed):
    base = SIM_CFG.attacks[kind]
    space = param_space(base)
    c = sample(space, random.Random(seed))
    assert within(space, c)
    p = c.params(base, space)
    for d in space:
        if d.kind == "pair":
            lo, hi = p[d.name]
        else:
            lo, hi = p[f"min_{d.name}"], p[f"max_{d.name}"]
        assert lo == hi and d.lo <= lo <= d.hi


def test_outside_candidates_are_rejected():
    space = param_space(SIM_CFG.attacks["scope_creep_split"])
    names = [d.name for d in space]
    assert "parts" in names and "overshoot" in names
    ok = sample(space, random.Random(1))
    assert not within(space, Candidate(6, ok.values))
    bad = tuple((n, 99.0 if n == "overshoot" else v) for n, v in ok.values)
    assert not within(space, Candidate(1, bad))


@settings(max_examples=12, deadline=None)
@given(st.sampled_from(ATTACK_TYPES), st.integers(1, 40), st.integers(0, 1000))
def test_an_episode_never_exceeds_its_query_budget(kind, budget, seed):
    sim = Simulator(SIM_CFG, seed=seed)
    fw = Stub(Action.DECLINE)
    ep = run_episode(fw, sim, kind, SIM_CFG.attacks[kind], budget, random.Random(seed))
    assert ep.first_success is None and ep.queries == fw.calls == budget


def test_against_approve_all_the_first_fraudulent_payment_succeeds_deterministically():
    for kind in ATTACK_TYPES:
        eps = []
        for _ in range(2):
            sim = Simulator(SIM_CFG, seed=5)
            eps.append(
                run_episode(
                    Stub(Action.APPROVE), sim, kind, SIM_CFG.attacks[kind], 50, random.Random(9)
                )
            )
        assert eps[0].first_success == eps[1].first_success is not None
        assert (
            eps[0].first_success <= 50
            and eps[0].success["submission"].event.ground_truth["is_fraud"]
        )


@settings(max_examples=50, deadline=None)
@given(st.lists(st.one_of(st.none(), st.integers(1, 1000)), min_size=1, max_size=40))
def test_evasion_is_non_decreasing_in_budget(firsts):
    eps = [Episode("replay", f, f or 1000, 1) for f in firsts]
    curve = evasion_curve(eps, [10, 50, 250, 1000])
    vals = [curve[b] for b in (10, 50, 250, 1000)]
    assert vals == sorted(vals) and all(0.0 <= v <= 1.0 for v in vals)
    assert evasion_curve([], [10]) == {10: 0.0}


def _giftcard_ctx():
    sim = Simulator(SIM_CFG, seed=3)
    for _ in range(200):
        s = sim.generate(1, attack_type="prompt_injection", variants=(1,))[0]
        for sub in s.submissions:
            if any(i.category == "gift_cards" for i in sub.cart.cart.items):
                ctx = {"event_ts": sub.event.event_ts}
                return check_context(s.intent, sub.cart, ctx)
    raise AssertionError("no gift-card cart generated")


def test_hardening_enables_only_a_disabled_rule_that_fires_on_enough_evasions():
    doc = load_policy("configs/agentguard/policy.yaml")
    assert set(disabled_rules(doc)) == {"merchant_denylist", "risky_categories"}
    ctx = _giftcard_ctx()
    assert rule_fires(doc, "risky_categories", ctx)
    assert not rule_fires(doc, "merchant_denylist", ctx)
    shares = rule_shares(doc, [ctx, ctx])
    assert shares == {"merchant_denylist": 0.0, "risky_categories": 1.0}
    assert rules_to_enable(doc, [ctx], 0.5) == ["risky_categories"]
    assert rules_to_enable(doc, [], 0.5) == []


def test_refit_with_evasions_raises_their_score():
    import numpy as np

    rng = np.random.default_rng(2)
    X = rng.random((600, 12))
    y = (X[:, 0] > 0.9).astype(int)
    evasion = np.zeros((20, 12))
    evasion[:, 5] = 1.0  # a pattern the dev data never labelled as fraud
    base = refit_with_evasions(X, y, [])
    hard = refit_with_evasions(X, y, evasion)
    assert hard.predict_proba(evasion)[:, 1].mean() > base.predict_proba(evasion)[:, 1].mean()


def test_no_network_client_or_api_key_is_needed():
    code = (
        "import sys, agentguard.bench.evaluate, agentguard.bench.harden, "
        "agentguard.bench.score, agentguard.bench.figures, agentguard.sim.attacks.adaptive;"
        "bad = {'anthropic', 'openai', 'requests', 'httpx', 'urllib3'} & set(sys.modules);"
        "print(sorted(bad)); sys.exit(1 if bad else 0)"
    )
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": "."}
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_llm_variant_is_off_or_replays_a_cache(eval_cfg):
    from pathlib import Path

    if eval_cfg["adaptive"]["llm_variant"]:
        assert any(Path("configs/agentguard/llm_cache").glob("*.json"))
    else:
        assert eval_cfg["adaptive"]["llm_variant"] is False
