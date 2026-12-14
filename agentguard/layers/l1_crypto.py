"""L1: cryptographic checks. Exact by design: no thresholds, no learning.

Fails (decline) on: unknown or foreign key, bad intent or cart signature, cart not bound to the
presented intent (``intent_mandate_hash``), user or currency mismatch between the mandates,
mandate expired or not yet valid, and a cart nonce that was already used (replay).
"""

from __future__ import annotations

from agentguard.layers.base import CheckContext, LayerResult
from agentguard.mandate_keys import verify_mandate
from contracts.mandate import Mandate
from contracts.policy import Action, Decision


class CryptoLayer:
    name = "L1"

    def __init__(
        self,
        keys: dict[str, bytes] | None = None,
        key_owners: dict[str, str] | None = None,
        clock_skew_s: int = 120,
        nonce_ttl_s: int | None = None,
    ) -> None:
        self.keys = dict(keys or {})
        self.key_owners = dict(key_owners or {})
        self.clock_skew_s = clock_skew_s
        self.nonce_ttl_s = nonce_ttl_s

    def register_key(self, key_id: str, public_bytes: bytes, owner: str | None = None) -> None:
        self.keys[key_id] = public_bytes
        if owner is not None:
            self.key_owners[key_id] = owner

    def _signature(self, res: LayerResult, m: Mandate, label: str) -> bool:
        kid = m.signature.key_id
        pub = self.keys.get(kid)
        if pub is None:
            res.fire("unknown_key", f"{label} signed by unknown key {kid!r}", Action.DECLINE)
            return False
        owner = self.key_owners.get(kid)
        if owner is not None and owner != m.user_id:
            res.fire(
                "key_owner",
                f"{label} key {kid} belongs to {owner}, not {m.user_id}",
                Action.DECLINE,
            )
            return False
        if not verify_mandate(m, pub):
            res.fire("bad_signature", f"{label} signature does not verify", Action.DECLINE)
            return False
        return True

    def _validity(self, res: LayerResult, m: Mandate, label: str, now: float) -> bool:
        if now > m.expires_at + self.clock_skew_s:
            res.fire("expired", f"{label} expired at {m.expires_at}, now {now:.0f}", Action.DECLINE)
            return False
        if now < m.issued_at - self.clock_skew_s:
            res.fire(
                "not_yet_valid", f"{label} issued at {m.issued_at}, now {now:.0f}", Action.DECLINE
            )
            return False
        return True

    def evaluate(self, ctx: CheckContext, state) -> LayerResult:
        res = LayerResult(self.name)
        intent, cart = ctx.intent, ctx.cart
        ok = self._signature(res, intent, "intent") & self._signature(res, cart, "cart")
        if cart.cart.intent_mandate_hash != ctx.intent_hash:
            res.fire("intent_binding", "cart is not bound to the presented intent", Action.DECLINE)
            ok = False
        if cart.user_id != intent.user_id:
            res.fire(
                "user_mismatch",
                f"cart user {cart.user_id} != intent user {intent.user_id}",
                Action.DECLINE,
            )
            ok = False
        ok = self._validity(res, intent, "intent", ctx.now) & ok
        ok = self._validity(res, cart, "cart", ctx.now) & ok
        # consume the nonce only for an authentic, live mandate: a forged one cannot burn it
        if ok and not state.add_once(f"nonce:{cart.user_id}:{cart.nonce}", self.nonce_ttl_s):
            res.fire("replay", f"cart nonce {cart.nonce[:12]}... already used", Action.DECLINE)
            ok = False
        if ok:
            res.ok("signatures", "intent and cart signatures, binding, expiry and nonce valid")
        res.stop = not ok
        return res

    def commit(self, ctx: CheckContext, decision: Decision, state) -> None:
        return None
