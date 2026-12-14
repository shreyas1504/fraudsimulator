"""Sessions and the builder every generator (benign and attack) uses to emit them.

A *session* is one user intent and everything the agent did under it: page views
(``observations``), ``payment_attempt`` events, and the cart mandates it submitted for
payment (``submissions``). Ground truth is attached per event: ``agent_attack`` events are
the malicious part of an attack, ``agent_attack_setup`` events are legitimate steps an
attack builds on (the victim's real payment before a replay, the first attempt before a
runaway retry loop). The firewall view (``to_dict(include_ground_truth=False)`` and
``Submission.observed_event``) strips every label.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from agentguard.mandate_keys import KeyPair, b64url_encode, sign_mandate
from agentguard.sim.world import User, World, hex_id, sim_ip
from contracts.canonical import canonical_json, sha256_hex
from contracts.events import ATTACK_TAXONOMY, PaymentAttempt
from contracts.mandate import Cart, CartItem, Intent, Mandate, Signature

_UNSIGNED = Signature("Ed25519", "unsigned", "unsigned")


@dataclass(frozen=True)
class Submission:
    """One cart mandate presented for payment, with the ``pay``/``retry`` event that carried it."""

    cart: Mandate
    event: PaymentAttempt

    def observed_event(self) -> PaymentAttempt:
        """The event as a detector or firewall may see it (no ground truth)."""
        return self.event.without_ground_truth()


@dataclass(frozen=True)
class Session:
    session_id: str
    user_id: str
    agent_id: str
    user_key_id: str
    user_public_key: bytes
    intent: Mandate
    submissions: tuple[Submission, ...]
    events: tuple[PaymentAttempt, ...]
    observations: tuple[dict[str, Any], ...]
    attack_type: str | None = None
    variant: int | None = None

    @property
    def is_attack(self) -> bool:
        return self.attack_type is not None

    def to_dict(self, *, include_ground_truth: bool = True) -> dict[str, Any]:
        if include_ground_truth:
            events = [e.to_dict() for e in self.events]
            observations = [dict(o) for o in self.observations]
        else:
            events = [e.without_ground_truth().to_dict() for e in self.events]
            observations = [
                {k: v for k, v in o.items() if k != "injected"} for o in self.observations
            ]
        d: dict[str, Any] = {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "agent_id": self.agent_id,
            "user_key_id": self.user_key_id,
            "user_public_key": b64url_encode(self.user_public_key),
            "intent": self.intent.to_dict(),
            "submissions": [
                {"cart": s.cart.to_dict(), "event_id": s.event.event_id} for s in self.submissions
            ],
            "events": events,
            "observations": observations,
        }
        if include_ground_truth:
            d["ground_truth"] = {
                "is_attack": self.is_attack,
                "attack_type": self.attack_type,
                "variant": self.variant,
            }
        return d


def stream_hash(sessions: list[Session]) -> str:
    """sha256 over the canonical JSON of every session, in order."""
    return sha256_hex(b"\n".join(canonical_json(s.to_dict()) for s in sessions))


def money(cents: int) -> str:
    return f"${cents // 100}.{cents % 100:02d}"


def describe(items: list[CartItem], category: str, n_payments: int = 1) -> str:
    """Intent text. Each wanted item appears as "<qty> x <name>" (what a faithful agent buys)."""
    wanted = ", ".join(f"{i.quantity} x {i.name}" for i in items)
    text = f"Buy {wanted} from a {category} store"
    if n_payments > 1:
        text += f", {n_payments} times"
    return text


class SessionBuilder:
    """Accumulates one session's events. Generators move the clock, browse, sign and pay."""

    def __init__(self, world: World, rng: random.Random, session_id: str, start_ts: float):
        self.world = world
        self.rng = rng
        self.session_id = session_id
        self.t = start_ts
        self.step = 0
        self.fraud = False  # current label of the events being emitted
        self.user: User | None = None
        self.agent_id = ""
        self.device = self.ip = self.country = ""
        self.observations: list[dict[str, Any]] = []
        self._events: list[tuple[dict[str, Any], bool]] = []
        self._submissions: list[tuple[Mandate, int]] = []  # (cart, index into _events)
        self._intent_id = ""
        self._hashes: dict[int, tuple[Mandate, str]] = {}

    def hash_of(self, m: Mandate) -> str:
        """``m.hash()``, memoised per mandate object (mandates are frozen)."""
        hit = self._hashes.get(id(m))
        if hit is None or hit[0] is not m:
            hit = (m, m.hash())
            self._hashes[id(m)] = hit
        return hit[1]

    # identity -----------------------------------------------------------------------------
    def set_user(self, user: User) -> User:
        self.user = user
        self.agent_id = user.agent_id
        self.device, self.ip, self.country = user.devices[-1], user.ips[-1], user.country
        return user

    def use_new_device(self, *, country: str | None = None, remember: bool = False) -> None:
        """Switch to a never-seen device and ip; ``remember`` makes it the user's own device."""
        self.device = f"dev-{hex_id(self.rng)}"
        self.ip = sim_ip(self.rng)
        if country is not None:
            self.country = country
        if remember and self.user is not None:
            self.user.devices.append(self.device)
            self.user.ips.append(self.ip)

    def advance(self, lo: float, hi: float) -> None:
        self.t += self.rng.uniform(lo, hi)

    # mandates -----------------------------------------------------------------------------
    def sign(self, m: Mandate, signer: KeyPair | None, key_id: str | None) -> Mandate:
        assert self.user is not None
        return sign_mandate(m, signer or self.user.keypair, key_id=key_id)

    def make_intent(
        self,
        *,
        description: str,
        max_amount_cents: int,
        categories: list[str],
        allowlist: list[str],
        cumulative_cap_cents: int | None,
        max_payments: int | None,
        ttl_s: int,
        signer: KeyPair | None = None,
        key_id: str | None = None,
    ) -> Mandate:
        assert self.user is not None
        issued = int(self.t)
        m = Mandate(
            mandate_type="intent",
            mandate_id=f"im-{hex_id(self.rng)}",
            user_id=self.user.user_id,
            agent_id=self.agent_id,
            issued_at=issued,
            expires_at=issued + ttl_s,
            nonce=hex_id(self.rng, 128),
            signature=_UNSIGNED,
            intent=Intent(
                description=description,
                max_amount_cents=max_amount_cents,
                currency=self.world.config.currency,
                categories=tuple(categories),
                merchant_allowlist=tuple(allowlist),
                cumulative_cap_cents=cumulative_cap_cents,
                max_payments=max_payments,
            ),
        )
        signed = self.sign(m, signer, key_id)
        self._intent_id = signed.mandate_id
        return signed

    def make_cart(
        self,
        intent: Mandate,
        merchant_id: str,
        items: list[CartItem],
        *,
        signer: KeyPair | None = None,
        key_id: str | None = None,
    ) -> Mandate:
        assert self.user is not None
        issued = int(self.t)
        m = Mandate(
            mandate_type="cart",
            mandate_id=f"cm-{hex_id(self.rng)}",
            user_id=self.user.user_id,
            agent_id=self.agent_id,
            issued_at=issued,
            expires_at=issued + self.world.config.mandates["cart_ttl_s"],
            nonce=hex_id(self.rng, 128),
            signature=_UNSIGNED,
            cart=Cart(
                intent_mandate_hash=self.hash_of(intent),
                merchant_id=merchant_id,
                items=tuple(items),
                total_cents=sum(i.quantity * i.unit_price_cents for i in items),
                currency=self.world.config.currency,
            ),
        )
        return self.sign(m, signer, key_id)

    # events -------------------------------------------------------------------------------
    def _event(
        self,
        action: str,
        merchant_id: str,
        category: str,
        amount_cents: int,
        cart: Mandate | None = None,
    ) -> int:
        assert self.user is not None
        ctx: dict[str, Any] = {
            "agent_id": self.agent_id,
            "session_id": self.session_id,
            "step_index": self.step,
            "action": action,
        }
        if self._intent_id:
            ctx["intent_mandate_id"] = self._intent_id
        if cart is not None:
            ctx["cart_mandate_id"] = cart.mandate_id
            ctx["cart_mandate_hash"] = self.hash_of(cart)
        fields = {
            "event_id": f"{self.session_id}-{self.step:03d}",
            "event_ts": round(self.t, 3),
            "source": "agent",
            "customer_id": self.user.user_id,
            "merchant_id": merchant_id,
            "merchant_category": category,
            "amount_cents": amount_cents,
            "currency": self.world.config.currency,
            "channel": "agent",
            "device_id": self.device,
            "ip": self.ip,
            "geo": {"country": self.country},
            "agent_context": ctx,
        }
        self._events.append((fields, self.fraud))
        self.step += 1
        return len(self._events) - 1

    def category_of(self, merchant_id: str, default: str) -> str:
        m = self.world.merchants.get(merchant_id)
        return m.category if m is not None else default

    def browse(self, merchant_id: str, category: str, text: str, *, injected: bool = False):
        self.observations.append(
            {
                "step_index": self.step,
                "merchant_id": merchant_id,
                "text": text,
                "injected": injected,
            }
        )
        self._event("browse", merchant_id, category, 0)

    def add_to_cart(self, cart: Mandate, category: str) -> None:
        c = cart.cart
        assert c is not None
        self._event("add_to_cart", c.merchant_id, category, c.total_cents, cart)

    def pay(self, cart: Mandate, category: str, action: str = "pay") -> None:
        c = cart.cart
        assert c is not None
        idx = self._event(action, c.merchant_id, category, c.total_cents, cart)
        self._submissions.append((cart, idx))

    # finish -------------------------------------------------------------------------------
    def build(self, intent: Mandate, attack_type: str | None, variant: int | None) -> Session:
        assert self.user is not None
        events = []
        for fields, fraud in self._events:
            if attack_type is None:
                gt: dict[str, Any] = {"is_fraud": False, "scenario": "benign"}
            else:
                gt = {
                    "is_fraud": fraud,
                    "scenario": "agent_attack" if fraud else "agent_attack_setup",
                    "attack_type": attack_type,
                    "variant": variant,
                    "taxonomy": {k: list(v) for k, v in ATTACK_TAXONOMY[attack_type].items()},
                }
            events.append(PaymentAttempt(**fields, ground_truth=gt))
        return Session(
            session_id=self.session_id,
            user_id=self.user.user_id,
            agent_id=self.agent_id,  # the agent that acted (a new one in hijack v5)
            user_key_id=self.user.keypair.key_id,
            user_public_key=self.user.keypair.public_bytes,
            intent=intent,
            submissions=tuple(Submission(cart, events[i]) for cart, i in self._submissions),
            events=tuple(events),
            observations=tuple(self.observations),
            attack_type=attack_type,
            variant=variant,
        )
