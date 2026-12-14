"""The AgentGuard firewall: layered checks on an agent payment, one decision with a reason trace.

    from agentguard import Firewall
    fw = Firewall.default(keys={key_id: public_key_bytes})
    decision = fw.check(intent_mandate, cart_mandate, {"event_ts": ...})

Layers run in order (L1 crypto, L2 policy, L3 intent, L4 behaviour). A failing L1 stops the
check: nothing about a forged or replayed mandate can be trusted. Rule layers set a *floor*
(step_up or decline); model layers give probabilities, combined as a noisy-OR. The cost policy
picks the cheapest action at or above the floor. Every decision is appended to a hash-chained
log, then each layer updates its state.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from agentguard.decision import CostPolicy, stricter
from agentguard.decision_log import DecisionLog
from agentguard.layers.base import CheckContext, LayerResult
from agentguard.layers.l1_crypto import CryptoLayer
from agentguard.layers.l2_policy import PolicyLayer, load_policy
from agentguard.layers.l3_intent import IntentJudge, IntentLayer
from agentguard.layers.l4_behavior import BehaviorLayer
from agentguard.mandate import MandateError, as_mandate
from agentguard.state import MemoryStateStore, StateStore
from contracts.events import PaymentAttempt
from contracts.policy import Action, CostConfig, Decision, ReasonTrace

LAYER_ORDER = ("L1", "L2", "L3", "L4")


def context_from_event(
    event: PaymentAttempt | Mapping[str, Any], observations: Iterable[Mapping[str, Any]] = ()
) -> dict[str, Any]:
    """The firewall's view of a ``payment_attempt`` event (ground truth is never read)."""
    e = event.to_dict() if isinstance(event, PaymentAttempt) else dict(event)
    ac = e.get("agent_context") or {}
    step = ac.get("step_index")
    obs = [
        {"merchant_id": o.get("merchant_id"), "text": o.get("text", "")}
        for o in observations
        if step is None or o.get("step_index", -1) < step
    ]
    return {
        "event_ts": e["event_ts"],
        "session_id": ac.get("session_id"),
        "agent_id": ac.get("agent_id"),
        "device_id": e.get("device_id"),
        "ip": e.get("ip"),
        "geo": e.get("geo") or {},
        "action": ac.get("action"),
        "observations": obs,
    }


def _order(results: list[LayerResult]) -> list[ReasonTrace]:
    """Reasons that drove the decision first: hard rule hits, then soft signals by score,
    then the passes. So ``reasons[0]`` always names the layer that fired."""
    hard, soft, passed = [], [], []
    for r in results:
        for t in r.reasons:
            if t.rule.endswith("_ok"):
                passed.append(t)
            elif r.floor is not None and t.score is None:
                hard.append(t)
            else:
                soft.append(t)
    soft.sort(key=lambda t: -(t.score or 0.0))
    return hard + soft + passed


class Firewall:
    def __init__(
        self,
        layers: Sequence[Any],
        policy: CostPolicy | None = None,
        state: StateStore | None = None,
        log: DecisionLog | None = None,
    ) -> None:
        self.layers = list(layers)
        self.policy = policy or CostPolicy(
            CostConfig(
                review_cost=1.0, friction_cost=2.0, decline_cost=25.0, step_up_catch_rate=0.95
            )
        )
        self.state = state if state is not None else MemoryStateStore()
        self.log = log if log is not None else DecisionLog()

    # construction --------------------------------------------------------------------------
    @classmethod
    def from_policy(
        cls,
        policy: str | dict[str, Any] | None = None,
        *,
        keys: Mapping[str, bytes] | None = None,
        key_owners: Mapping[str, str] | None = None,
        layers: Iterable[str] | None = None,
        state: StateStore | None = None,
        log: DecisionLog | None = None,
        judge: IntentJudge | None = None,
    ) -> Firewall:
        doc = load_policy(policy)
        names = tuple(layers) if layers is not None else tuple(doc["layers"])
        unknown = sorted(set(names) - set(LAYER_ORDER))
        if unknown:
            raise ValueError(f"unknown layers {unknown}; known {LAYER_ORDER}")
        built: list[Any] = []
        for name in LAYER_ORDER:
            if name not in names:
                continue
            if name == "L1":
                l1 = doc.get("l1", {})
                built.append(
                    CryptoLayer(
                        dict(keys or {}),
                        dict(key_owners or {}),
                        clock_skew_s=l1.get("clock_skew_s", 120),
                        nonce_ttl_s=l1.get("nonce_ttl_s"),
                    )
                )
            elif name == "L2":
                built.append(PolicyLayer.from_policy(doc))
            elif name == "L3":
                built.append(IntentLayer.from_policy(doc, judge))
            else:
                built.append(BehaviorLayer.from_policy(doc))
        c = doc["cost"]
        policy_obj = CostPolicy(
            CostConfig(
                c["review_cost"],
                c["friction_cost"],
                c["decline_cost"],
                c["step_up_catch_rate"],
                c.get("currency", "USD"),
            ),
            min_step_up_probability=doc.get("decision", {}).get("min_step_up_probability", 0.0),
            version=doc["policy_version"],
        )
        return cls(built, policy_obj, state, log)

    @classmethod
    def default(cls, keys: Mapping[str, bytes] | None = None, **kw: Any) -> Firewall:
        """The packaged default policy (agentguard/policy.yaml), all four layers."""
        return cls.from_policy(None, keys=keys, **kw)

    def layer(self, name: str) -> Any:
        return next(x for x in self.layers if x.name == name)

    # the check -----------------------------------------------------------------------------
    def check(self, intent: Any, cart: Any, context: Mapping[str, Any] | None = None) -> Decision:
        t0 = time.perf_counter()
        context = dict(context or {})
        now = float(context.get("event_ts", time.time()))
        try:
            im, cm = as_mandate(intent, "intent"), as_mandate(cart, "cart")
        except MandateError as e:
            d = self.policy.decide(
                1.0,
                0,
                {
                    "floor": Action.DECLINE,
                    "reasons": [ReasonTrace("L1", "malformed", str(e)[:300])],
                },
            )
            return self._finish(d, t0, None, context)

        ctx = CheckContext(im, cm, context, now, im.hash(), cm.hash())
        results: list[LayerResult] = []
        for layer in self.layers:
            r = layer.evaluate(ctx, self.state)
            results.append(r)
            if r.stop:
                break

        floor: Action | None = None
        q = 1.0
        for r in results:
            floor = stricter(floor, r.floor)
            if r.probability is not None:
                q *= 1.0 - r.probability
        p = 1.0 - q
        if floor is Action.DECLINE:
            p = 1.0
        d = self.policy.decide(p, ctx.amount_cents, {"floor": floor, "reasons": _order(results)})
        ran = {r.layer for r in results}
        for layer in self.layers:
            if layer.name in ran:
                layer.commit(ctx, d, self.state)
        return self._finish(d, t0, ctx, context)

    def _finish(self, d: Decision, t0: float, ctx: CheckContext | None, context) -> Decision:
        record = {
            "session_id": context.get("session_id"),
            "event_ts": context.get("event_ts"),
            "intent_mandate_id": ctx.intent.mandate_id if ctx else None,
            "cart_mandate_id": ctx.cart.mandate_id if ctx else None,
            "cart_mandate_hash": ctx.cart_hash if ctx else None,
            "decision": d.to_dict(),  # latency excluded: the chain must be reproducible
        }
        self.log.append(record)
        return Decision(
            action=d.action,
            probability=d.probability,
            amount_cents=d.amount_cents,
            expected_cost=d.expected_cost,
            reasons=d.reasons,
            policy_version=d.policy_version,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )
