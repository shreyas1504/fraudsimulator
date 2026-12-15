"""Minimal expected-cost decision policy: approve, step up (ask the human), or decline.

With fraud probability ``p``, amount ``A`` (currency units) and ``CostConfig`` (c_r review,
c_f friction, c_d false decline, s step-up catch rate):

    approve : p * A
    step_up : c_r + (1 - p) * c_f + p * (1 - s) * A
    decline : (1 - p) * c_d

The cheapest action wins, subject to a *floor* set by a hard rule (a decline rule cannot be
overridden by a cheap approve) and an optional ``min_step_up_probability`` that keeps
low-score payments approved (X3 calibrates it to the friction budget).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from contracts.policy import Action, CostConfig, Decision, ReasonTrace

SEVERITY = {Action.APPROVE: 0, Action.STEP_UP: 1, Action.DECLINE: 2}


def stricter(a: Action | None, b: Action | None) -> Action | None:
    if a is None:
        return b
    if b is None:
        return a
    return a if SEVERITY[a] >= SEVERITY[b] else b


class CostPolicy:
    def __init__(
        self,
        cost: CostConfig,
        *,
        min_step_up_probability: float = 0.0,
        version: str = "agentguard-cost-1",
    ) -> None:
        self.cost = cost
        self.min_step_up_probability = float(min_step_up_probability)
        self.version = version

    def expected_costs(self, p: float, amount_cents: int) -> dict[str, float]:
        c, a = self.cost, amount_cents / 100.0
        return {
            "approve": p * a,
            "step_up": c.review_cost
            + (1 - p) * c.friction_cost
            + p * (1 - c.step_up_catch_rate) * a,
            "decline": (1 - p) * c.decline_cost,
        }

    def best_action(self, p: float, amount_cents: int) -> Action:
        """The action before the friction gate and any rule floor."""
        costs = self.expected_costs(p, amount_cents)
        return Action(min(costs, key=lambda k: (costs[k], SEVERITY[Action(k)])))

    def decide(self, probability: float, amount_cents: int, context: Mapping[str, Any]) -> Decision:
        p = min(1.0, max(0.0, float(probability)))
        costs = self.expected_costs(p, amount_cents)
        floor: Action | None = context.get("floor")
        if p < self.min_step_up_probability:
            best = Action.APPROVE
        else:
            best = self.best_action(p, amount_cents)
        action = stricter(best, floor) or best
        if action is Action.STEP_UP and floor is Action.STEP_UP:
            rule = "rule_floor"  # X6b fix A: forced by an L1-L3 rule regardless of the score
        elif action is not best:
            rule = "floor"
        else:
            rule = "lowest_expected_cost"
        reasons: list[ReasonTrace] = list(context.get("reasons", []))
        reasons.append(
            ReasonTrace(
                "decision",
                rule,
                f"{action.value}: p={p:.4f}, amount={amount_cents}c, "
                + ", ".join(f"{k}={v:.2f}" for k, v in costs.items()),
                score=p,
            )
        )
        return Decision(
            action=action,
            probability=p,
            amount_cents=int(amount_cents),
            expected_cost=costs,
            reasons=reasons,
            policy_version=self.version,
        )


# X6: M4's calibrated three-way policy -------------------------------------------------------
class InterpCalibrator:
    """A fitted isotonic map stored as its knots (``x`` ascending, ``y`` in [0, 1]); applied by
    linear interpolation, clipped at the ends: exactly scikit-learn's ``IsotonicRegression``
    prediction with ``out_of_bounds="clip"``, which the lab's ``IsotonicCalibrator`` uses."""

    name = "isotonic"

    def __init__(self, x: Sequence[float], y: Sequence[float]) -> None:
        self.x = np.asarray(x, dtype=float)
        self.y = np.asarray(y, dtype=float)
        if self.x.shape != self.y.shape or self.x.ndim != 1 or len(self.x) == 0:
            raise ValueError("calibrator knots x and y must be equal-length, non-empty")
        if np.any(np.diff(self.x) < 0) or np.any(np.diff(self.y) < 0):
            raise ValueError("calibrator knots must be non-decreasing")

    @classmethod
    def from_isotonic(cls, cal: Any) -> InterpCalibrator:
        m = cal.model_
        return cls(m.X_thresholds_, m.y_thresholds_)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> InterpCalibrator:
        return cls(d["x"], d["y"])

    def to_dict(self) -> dict[str, list[float]]:
        return {"x": [float(v) for v in self.x], "y": [float(v) for v in self.y]}

    def transform(self, scores: Any) -> np.ndarray:
        s = np.asarray(scores, dtype=float)
        if len(self.x) == 1:
            return np.full(s.shape, float(self.y[0]))
        return np.interp(s, self.x, self.y)


def base_rate_weights(
    session_ids: Sequence[Any], attack_session: Sequence[bool], attack_rate: float
) -> np.ndarray:
    """X6b fix B: per-payment weights for fitting the calibrator at a stated base rate. Each
    session's payments share one session weight equally (a session that submits many payments
    does not count many times), and attack sessions carry ``attack_rate`` of the total weight,
    benign sessions the rest. Weights sum to 1."""
    sess = np.asarray(session_ids)
    attack = np.asarray(attack_session, dtype=bool)
    if not 0.0 < attack_rate < 1.0:
        raise ValueError("attack_rate must be strictly between 0 and 1")
    uniq, inv, n_pay = np.unique(sess, return_inverse=True, return_counts=True)
    sess_attack = np.zeros(len(uniq), dtype=bool)
    sess_attack[inv] = attack
    n_attack = int(sess_attack.sum())
    n_benign = len(uniq) - n_attack
    if n_attack == 0 or n_benign == 0:
        raise ValueError("base-rate weights need both attack and benign sessions")
    per_session = np.where(sess_attack, attack_rate / n_attack, (1.0 - attack_rate) / n_benign)
    return per_session[inv] / n_pay[inv]


def fit_weighted_isotonic(scores: Any, y: Any, weights: Any) -> InterpCalibrator:
    """Isotonic calibration with sample weights (X6b fix B), with the lab calibrator's settings
    (``y`` in [0, 1], clipped out of range), stored as knots."""
    from sklearn.isotonic import IsotonicRegression

    m = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(
        np.asarray(scores, float), np.asarray(y, float), sample_weight=np.asarray(weights, float)
    )
    return InterpCalibrator(m.X_thresholds_, m.y_thresholds_)


class CalibratedThreeWayPolicy(CostPolicy):
    """The lab's ``ThreeWayPolicy`` (fraudlab/decision/policy.py, M4) on the calibrated
    probability, inside AgentGuard's guard rails: a hard-rule floor is never overridden and the
    friction gate (``min_step_up_probability``, on the uncalibrated score) is kept, so X3's
    calibration procedure applies unchanged."""

    def __init__(
        self,
        cost: CostConfig,
        calibrator: InterpCalibrator,
        *,
        mode: str = "expected_cost",
        t_step: float | None = None,
        t_decline: float | None = None,
        min_step_up_probability: float = 0.0,
        version: str = "agentguard-x6-three-way-1",
    ) -> None:
        from fraudlab.decision.policy import ThreeWayPolicy

        super().__init__(cost, min_step_up_probability=min_step_up_probability, version=version)
        self.calibrator = calibrator
        self.lab = ThreeWayPolicy(
            cost, mode, t_step=t_step, t_decline=t_decline, calibrator=calibrator
        )

    @property
    def mode(self) -> str:
        return self.lab.mode

    def best_action(self, p: float, amount_cents: int) -> Action:
        code = int(self.lab.actions(np.array([p]), np.array([amount_cents / 100.0]))[0])
        return (Action.APPROVE, Action.STEP_UP, Action.DECLINE)[code]

    def decide(self, probability: float, amount_cents: int, context: Mapping[str, Any]) -> Decision:
        d = super().decide(probability, amount_cents, context)
        q = float(self.calibrator.transform([min(1.0, max(0.0, float(probability)))])[0])
        reasons = list(d.reasons)
        last = reasons[-1]
        reasons[-1] = ReasonTrace(
            last.layer,
            last.rule,
            f"{last.detail}; calibrated p={q:.4f}, three-way {self.lab.mode}",
            last.score,
        )
        return Decision(
            action=d.action,
            probability=d.probability,
            amount_cents=d.amount_cents,
            expected_cost=self.expected_costs(q, amount_cents),
            reasons=reasons,
            policy_version=d.policy_version,
        )

    def describe(self) -> dict[str, Any]:
        return {**self.lab.describe(), "min_step_up_probability": self.min_step_up_probability}


def policy_from_doc(doc: Mapping[str, Any]) -> CostPolicy:
    """The decision policy a validated policy document asks for (X6 flag ``decision``)."""
    c = doc["cost"]
    cost = CostConfig(
        c["review_cost"],
        c["friction_cost"],
        c["decline_cost"],
        c["step_up_catch_rate"],
        c.get("currency", "USD"),
    )
    dec = doc.get("decision", {}) or {}
    gate = dec.get("min_step_up_probability", 0.0)
    if not (doc.get("upgrades") or {}).get("decision"):
        return CostPolicy(cost, min_step_up_probability=gate, version=doc["policy_version"])
    tw = dec["three_way"]
    return CalibratedThreeWayPolicy(
        cost,
        InterpCalibrator.from_dict(dec["calibrator"]),
        mode=tw["mode"],
        t_step=tw.get("t_step"),
        t_decline=tw.get("t_decline"),
        min_step_up_probability=gate,
        version=f"{doc['policy_version']}+x6-three-way",
    )
