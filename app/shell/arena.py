"""Agent Checkout Arena: one simulated shopper, one optional attack, the real firewall.

Everything here is logic with no Streamlit in it, so it is tested directly and the page stays
thin. ``run_scenario`` generates a session with the frozen simulator (``agentguard.sim``), then
feeds every payment the agent submits to a real ``agentguard.Firewall`` instance, in order, with
its in-memory state store. Nothing is replayed from a file: the decisions, reason traces and
layer states shown on the page are whatever ``Firewall.check`` returned a moment ago.

Honesty notes the page repeats: the shopper and its signed intent come from the simulator (free
text intents cannot be signed here); the ground-truth label of each payment is shown only as a
demo annotation and is never given to the firewall; the policy is the one X3 calibrated when its
results file is present, else the packaged default.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from agentguard import Firewall, context_from_event
from agentguard.sim import Simulator
from agentguard.sim.attacks import GENERATORS
from agentguard.sim.session import money
from contracts.events import ATTACK_TYPES
from contracts.policy import Action, Decision

from .results import results_dir

LAYERS = ("L1", "L2", "L3", "L4")
LAYER_NAMES = {
    "L1": "L1 Crypto: are the mandates genuine and unused?",
    "L2": "L2 Policy: is it inside what the user allowed?",
    "L3": "L3 Intent: does the cart match what was asked?",
    "L4": "L4 Behaviour: is this normal for this user and agent?",
}
BENIGN_LABEL = "No attack (a normal shopper)"
WAKE_NOTE = (
    "Free hosts put idle apps to sleep. If this page took a while to appear it was waking up; "
    "the firewall itself starts in a fraction of that and runs in this page's process, with no "
    "backend, no network and no API key."
)
POLICY_SOURCE_X3 = "calibrated policy from X3 (results/agentguard/x3_eval.json)"
POLICY_SOURCE_DEFAULT = "packaged default policy (X3 results not found)"
X3_RESULTS = Path("agentguard") / "x3_eval.json"


@dataclass(frozen=True)
class Attack:
    key: str
    label: str
    blurb: str
    expected_layers: tuple[str, ...]
    known_miss: bool = False


ATTACKS: dict[str, Attack] = {
    a.key: a
    for a in (
        Attack(
            "prompt_injection",
            "Prompt injection: hidden instructions in a merchant page",
            "A page the agent reads tells it to add something the user never asked for. The "
            "agent obeys and signs a cart that is valid but not what the user wanted.",
            ("L2", "L3"),
        ),
        Attack(
            "mandate_tampering",
            "Mandate tampering: the cart is altered after signing",
            "Someone changes the cart after it was signed, so the signature no longer matches.",
            ("L1",),
        ),
        Attack(
            "replay",
            "Replay: an old signed cart is paid again",
            "A genuine signed cart is submitted a second time.",
            ("L1",),
        ),
        Attack(
            "hijacked_credentials",
            "Hijacked credentials: a thief uses the agent's own keys",
            "The attacker holds the real keys and behaves plausibly. Signatures, scope and cart "
            "all look right; only behaviour could give it away.",
            (),
            known_miss=True,
        ),
        Attack(
            "scope_creep_split",
            "Scope creep: one big purchase split into many small ones",
            "Each payment is small enough to pass alone; together they exceed what was allowed.",
            ("L2",),
        ),
        Attack(
            "typosquat_merchant",
            "Look-alike merchant: checkout moves to a typosquat store",
            "The agent pays a store whose name imitates an allowed merchant.",
            ("L2", "L3"),
        ),
        Attack(
            "runaway_retry",
            "Runaway retry: the agent loops on the same payment",
            "A bug or a trap makes the agent retry the payment again and again.",
            ("L1", "L2"),
        ),
    )
}
assert tuple(ATTACKS) == ATTACK_TYPES == tuple(GENERATORS)

LABEL_TO_KEY = {a.label: a.key for a in ATTACKS.values()}


# ---------------------------------------------------------------------------- policy and results
def _read_x3(directory: Path | None) -> dict[str, Any] | None:
    path = (directory or results_dir()) / X3_RESULTS
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def load_policy(directory: Path | None = None) -> tuple[dict[str, Any] | None, str]:
    """The calibrated policy X3 recorded, or ``None`` (the packaged default) with a label."""
    env = _read_x3(directory)
    try:
        doc = env["metrics"]["policy_full"]["value"]  # type: ignore[index]
    except (KeyError, TypeError):
        return None, POLICY_SOURCE_DEFAULT
    return (doc, POLICY_SOURCE_X3) if isinstance(doc, dict) else (None, POLICY_SOURCE_DEFAULT)


def x3_catch_rate(kind: str, directory: Path | None = None) -> float | None:
    """The attack's catch rate on the X3 evaluation split, if the results file is present."""
    env = _read_x3(directory)
    try:
        return float(env["metrics"]["per_attack_catch_rate"]["value"][kind]["value"])  # type: ignore[index]
    except (KeyError, TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------- the memo
@dataclass(frozen=True)
class Memo:
    text: str
    facts: tuple[str, ...]
    verified: bool


def _haystack(decision: Decision, merchant: str) -> str:
    return (
        json.dumps(decision.to_dict(), ensure_ascii=False)
        + f" {merchant} {money(decision.amount_cents)}"
    )


def _compose(decision: Decision, merchant: str) -> tuple[str, tuple[str, ...]]:
    top = decision.reasons[0]
    facts = (decision.action.value, top.layer, top.rule, top.detail, merchant)
    text = (
        f"Decision: {decision.action.value}. "
        f"{top.layer} rule {top.rule}: {top.detail}. "
        f"Merchant {merchant}, amount {money(decision.amount_cents)}."
    )
    return text, (*facts, money(decision.amount_cents))


def verify_memo(memo: Memo, decision: Decision, *, merchant: str) -> bool:
    """A memo is accepted only if it is exactly what the trace supports.

    Every fact it cites must occur in the decision's own trace (or the merchant and amount the
    payment carried), and the text must be the template rendering of those facts: a sentence
    that is not backed by the trace cannot pass.
    """
    text, facts = _compose(decision, merchant)
    hay = _haystack(decision, merchant)
    return (
        memo.text == text
        and tuple(memo.facts) == facts
        and all(f in hay and f in memo.text for f in memo.facts)
    )


def make_memo(decision: Decision, *, merchant: str) -> Memo:
    """A short memo grounded in the decision's reason trace, then verified against it."""
    text, facts = _compose(decision, merchant)
    draft = Memo(text, facts, False)
    return Memo(text, facts, verify_memo(draft, decision, merchant=merchant))


# ---------------------------------------------------------------------------- scenario
def layer_states(decision: Decision) -> dict[str, str]:
    """Per layer: ``fired`` (it drove a non-approve decision), ``passed`` or ``not_run``."""
    hits = [r for r in decision.reasons if r.layer in LAYERS and not r.rule.endswith("_ok")]
    hard = [r for r in hits if r.score is None]
    driving = (hard or hits) if decision.action is not Action.APPROVE else []
    fired = {r.layer for r in driving}
    ran = {r.layer for r in decision.reasons if r.layer in LAYERS}
    return {
        layer: "fired" if layer in fired else "passed" if layer in ran else "not_run"
        for layer in LAYERS
    }


@dataclass
class Step:
    kind: str  # "browse" | "cart" | "pay"
    text: str
    merchant: str
    injected: bool = False
    decision: Decision | None = None
    malicious: bool | None = None  # ground truth, a demo annotation the firewall never sees
    layers: dict[str, str] = field(default_factory=dict)
    memo: Memo | None = None


@dataclass
class Scenario:
    attack: str | None
    variant: int
    seed: int
    intent_text: str
    steps: list[Step]
    policy_source: str

    @property
    def pays(self) -> list[Step]:
        return [s for s in self.steps if s.kind == "pay"]

    @property
    def malicious_total(self) -> int:
        return sum(1 for p in self.pays if p.malicious)

    @property
    def got_through(self) -> int:
        return sum(
            1
            for p in self.pays
            if p.malicious and p.decision is not None and p.decision.action is Action.APPROVE
        )

    @property
    def stopped(self) -> bool | None:
        """None for a benign run; else whether any malicious payment was not approved."""
        if self.attack is None:
            return None
        return self.got_through < self.malicious_total


def _build_firewall(sim: Simulator, policy: dict[str, Any] | None) -> Firewall:
    owners = {u.keypair.key_id: u.user_id for u in sim.users.values()}
    if policy is None:
        return Firewall.default(keys=sim.key_registry, key_owners=owners)
    return Firewall.from_policy(policy, keys=sim.key_registry, key_owners=owners)


def run_scenario(
    attack: str | None,
    *,
    variant: int = 1,
    seed: int = 1,
    policy: dict[str, Any] | None = None,
    policy_source: str | None = None,
) -> Scenario:
    """Generate the shopper's session and run every payment through a real ``Firewall``."""
    sim = Simulator(seed=seed)
    if attack is None:
        session = sim.generate(1, benign_only=True)[0]
    else:
        session = sim.generate(1, attack_type=attack, variants=[variant])[0]
    fw = _build_firewall(sim, policy)
    subs = {s.event.event_id: s for s in session.submissions}
    seen = {o["step_index"]: o for o in session.observations}

    steps: list[Step] = []
    for e in session.events:
        ac = e.agent_context or {}
        act = ac.get("action")
        if act == "browse":
            o = seen.get(ac.get("step_index"), {})
            steps.append(
                Step(
                    "browse",
                    str(o.get("text", f"Browsed {e.merchant_id}")),
                    e.merchant_id,
                    injected=bool(o.get("injected")),
                )
            )
        elif act == "add_to_cart":
            steps.append(Step("cart", f"Added items to the cart at {e.merchant_id}", e.merchant_id))
        elif e.event_id in subs:
            sub = subs[e.event_id]
            ctx = context_from_event(sub.observed_event(), session.observations)
            decision = fw.check(session.intent, sub.cart, ctx)
            merchant = sub.cart.cart.merchant_id if sub.cart.cart else e.merchant_id
            steps.append(
                Step(
                    "pay",
                    f"Pay {money(e.amount_cents)} to {merchant}"
                    + (" (retry)" if act == "retry" else ""),
                    merchant,
                    decision=decision,
                    malicious=bool((e.ground_truth or {}).get("is_fraud")),
                    layers=layer_states(decision),
                    memo=make_memo(decision, merchant=merchant),
                )
            )
    intent = session.intent.intent
    assert intent is not None
    return Scenario(
        attack,
        variant,
        seed,
        intent.description,
        steps,
        policy_source or (POLICY_SOURCE_X3 if policy is not None else POLICY_SOURCE_DEFAULT),
    )
