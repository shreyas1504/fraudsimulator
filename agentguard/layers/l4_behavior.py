"""L4: behavioural model over in-process session history.

Features come only from what the firewall has seen before this payment (``StateStore``): is the
device, ip, country, agent, category or merchant new for this user, is the amount unusual for
them, is the hour unfamiliar, how fast is this agent paying, how often has this intent been
used. ``BehaviorModel`` is a logistic model that obeys ``contracts.detector.Detector``.

The default weights are stated priors, not fitted on any data; X3 fits the model on its
development split (docs/preregistration/x3-eval.md). History is updated only from approved
payments, so a stepped-up or declined attacker does not teach the model their device.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from agentguard.layers.base import CheckContext, LayerResult
from contracts import CONTRACT_VERSION
from contracts.policy import Action, Decision, ReasonTrace

FEATURES = (
    "new_device",
    "new_ip",
    "new_country",
    "new_agent",
    "cold_start",
    "amount_vs_median",
    "agent_velocity",
    "intent_attempts",
    "hour_unfamiliar",
    "amount_to_limit",
    "new_category",
    "new_merchant",
)
DEFAULT_WEIGHTS = {
    "new_device": 2.5,
    "new_ip": 1.0,
    "new_country": 2.5,
    "new_agent": 2.0,
    "cold_start": 1.0,
    "amount_vs_median": 0.8,
    "agent_velocity": 1.2,
    "intent_attempts": 0.6,
    "hour_unfamiliar": 1.5,
    "amount_to_limit": 1.0,
    "new_category": 0.6,
    "new_merchant": 0.3,
}
DEFAULT_BIAS = -6.0
BINARY = {
    "new_device",
    "new_ip",
    "new_country",
    "new_agent",
    "cold_start",
    "hour_unfamiliar",
    "new_category",
    "new_merchant",
}


class BehaviorModel:
    """Logistic model, P(fraud) = sigmoid(w . x + b). ``fit`` uses scikit-learn (lbfgs)."""

    name = "agentguard-l4-logistic"
    contract_version = CONTRACT_VERSION

    def __init__(self, weights: dict[str, float] | None = None, bias: float | None = None):
        w = {**DEFAULT_WEIGHTS, **(weights or {})}
        self.coef_ = np.array([w[f] for f in FEATURES], dtype=float)
        self.intercept_ = DEFAULT_BIAS if bias is None else float(bias)

    def fit(self, X: Any, y: Any, sample_weight: Any = None) -> BehaviorModel:
        from sklearn.linear_model import LogisticRegression

        m = LogisticRegression(max_iter=2000)
        m.fit(np.asarray(X, dtype=float), np.asarray(y), sample_weight=sample_weight)
        self.coef_ = m.coef_[0].astype(float)
        self.intercept_ = float(m.intercept_[0])
        return self

    def score(self, x: np.ndarray) -> float:
        z = float(x @ self.coef_ + self.intercept_)
        return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, z))))

    def predict_proba(self, X: Any) -> np.ndarray:
        z = np.clip(np.asarray(X, dtype=float) @ self.coef_ + self.intercept_, -60, 60)
        p = 1.0 / (1.0 + np.exp(-z))
        return np.column_stack([1.0 - p, p])

    def weights(self) -> dict[str, float]:
        return dict(zip(FEATURES, map(float, self.coef_), strict=True))


class XGBoostBehaviorModel:
    """X6: the M3 leaderboard winner on the simulator (XGBoost, its selected configuration read
    from ``results/lab/m3_leaderboard.json``) over the same L4 features, behind the same
    ``Detector`` interface. Fitted with the lab's ``XGBoostDetector``; stored as XGBoost's JSON
    model; scored single-threaded so a decision does not wait on a thread pool."""

    name = "agentguard-l4-xgboost"
    contract_version = CONTRACT_VERSION

    def __init__(self, booster: Any = None, *, params: dict[str, Any] | None = None, seed: int = 0):
        self.booster = booster
        self.params = dict(params if params is not None else m3_winner_config())
        self.seed = int(seed)

    @classmethod
    def unfitted(cls, seed: int = 0) -> XGBoostBehaviorModel:
        return cls(None, seed=seed)

    @classmethod
    def fit_new(
        cls, X: Any, y: Any, seed: int = 0, sample_weight: Any = None, *, monotone: bool = False
    ) -> XGBoostBehaviorModel:
        """``monotone`` (X6b fix C): risk never falls when a feature rises, with the signs of
        launch 1's default weights (``monotone_constraints``)."""
        model = cls.unfitted(seed)
        if monotone:
            signs = ",".join(str(s) for s in monotone_constraints())
            model.params["monotone_constraints"] = f"({signs})"
        return model.fit(X, y, sample_weight)

    def fit(self, X: Any, y: Any, sample_weight: Any = None) -> XGBoostBehaviorModel:
        from fraudlab.models.zoo import XGBoostDetector

        params = dict(self.params)
        mono = params.pop("monotone_constraints", None)
        if mono is None:
            det = XGBoostDetector(params, seed=self.seed)
        else:
            # The lab detector accepts only its M3 search space; X6b fix C adds the constraint
            # to the classifier it builds, every other setting the lab's.
            class _Monotone(XGBoostDetector):
                def _build(self) -> Any:
                    return super()._build().set_params(monotone_constraints=mono)

            det = _Monotone(params, seed=self.seed)
        det.fit(X, y, sample_weight)
        self.booster = det.model.get_booster()
        self.booster.set_param({"nthread": 1})
        return self

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.booster.save_model(str(p))
        return p

    @classmethod
    def load(cls, path: str | Path) -> XGBoostBehaviorModel:
        import xgboost as xgb

        b = xgb.Booster(params={"nthread": 1})
        b.load_model(str(path))
        return cls(b)

    def _p(self, X: np.ndarray) -> np.ndarray:
        if self.booster is None:
            raise RuntimeError("XGBoostBehaviorModel is not fitted")
        p = self.booster.inplace_predict(np.asarray(X, dtype=float), predict_type="value")
        return np.clip(np.asarray(p, dtype=float).reshape(-1), 0.0, 1.0)

    def score(self, x: np.ndarray) -> float:
        return float(self._p(np.asarray(x, dtype=float).reshape(1, -1))[0])

    def predict_proba(self, X: Any) -> np.ndarray:
        p = self._p(np.asarray(X, dtype=float))
        return np.column_stack([1.0 - p, p])


def monotone_constraints() -> tuple[int, ...]:
    """X6b fix C: one XGBoost monotone constraint per L4 feature, in ``FEATURES`` order, the sign
    of launch 1's default weight (stated priors, not fitted; all positive)."""
    return tuple(int(np.sign(DEFAULT_WEIGHTS[f])) for f in FEATURES)


def m3_winner_config() -> dict[str, Any]:
    """The configuration M3 selected for XGBoost on the simulator (rank 1 there)."""
    path = Path(__file__).resolve().parents[2] / "results" / "lab" / "m3_leaderboard.json"
    lb = json.loads(path.read_text())["metrics"]["leaderboard"]["value"]["simulator"]
    top = lb["ranking"][0]
    if top["model"] != "xgboost":
        raise ValueError(f"M3 simulator winner is {top['model']!r}, not xgboost")
    return dict(top["config"])


def _k(user: str, what: str) -> str:
    return f"l4:{user}:{what}"


def extract_features(ctx: CheckContext, state, velocity_window_s: float = 60.0) -> dict[str, float]:
    """Feature values for this payment from the history *before* it (read-only)."""
    user = ctx.intent.user_id
    cart = ctx.cart.cart
    n = state.get_int(_k(user, "n"))
    seen = n > 0
    device = str(ctx.get("device_id", ""))
    ip = str(ctx.get("ip", ""))
    country = str((ctx.get("geo") or {}).get("country", ""))
    agent = str(ctx.get("agent_id") or ctx.cart.agent_id)
    cats = {i.category for i in cart.items}

    amounts = state.values(_k(user, "log_amount"))
    excess = 0.0
    if amounts:
        med = float(np.median(amounts))
        excess = max(0.0, min(5.0, math.log1p(ctx.amount_cents) - med))

    hour = int(ctx.now // 3600 % 24)
    unfamiliar = 0.0
    if n >= 5:
        near = sum(state.get_int(_k(user, f"h{(hour + d) % 24}")) for d in (-2, -1, 0, 1, 2))
        unfamiliar = 1.0 if near == 0 else 0.0

    limit = max(1, ctx.intent.intent.max_amount_cents)
    return {
        "new_device": float(seen and not state.sismember(_k(user, "dev"), device)),
        "new_ip": float(seen and not state.sismember(_k(user, "ip"), ip)),
        "new_country": float(seen and not state.sismember(_k(user, "geo"), country)),
        "new_agent": float(seen and not state.sismember(_k(user, "agent"), agent)),
        "cold_start": float(not seen),
        "amount_vs_median": excess,
        "agent_velocity": math.log1p(
            state.count_between(f"l4:agent:{agent}", ctx.now - velocity_window_s, ctx.now)
        ),
        "intent_attempts": math.log1p(state.get_int(f"l4:intent:{ctx.intent.mandate_id}")),
        "hour_unfamiliar": unfamiliar,
        "amount_to_limit": min(2.0, ctx.amount_cents / limit),
        "new_category": float(seen and any(not state.sismember(_k(user, "cat"), c) for c in cats)),
        "new_merchant": float(seen and not state.sismember(_k(user, "merchant"), cart.merchant_id)),
    }


class BehaviorLayer:
    name = "L4"

    def __init__(
        self,
        model: BehaviorModel | XGBoostBehaviorModel | None = None,
        *,
        history_len: int = 50,
        velocity_window_s: float = 60.0,
    ) -> None:
        self.model = model or BehaviorModel()
        self.history_len = history_len
        self.velocity_window_s = velocity_window_s

    @classmethod
    def from_policy(cls, policy: dict[str, Any]) -> BehaviorLayer:
        c = policy.get("l4", {})
        if (policy.get("upgrades") or {}).get("behavior"):
            model: Any = XGBoostBehaviorModel.load(c["model_path"])
        else:
            model = BehaviorModel(c.get("weights"), c.get("bias"))
        return cls(
            model,
            history_len=c.get("history_len", 50),
            velocity_window_s=c.get("velocity_window_s", 60.0),
        )

    def features(self, ctx: CheckContext, state) -> dict[str, float]:
        return extract_features(ctx, state, self.velocity_window_s)

    def evaluate(self, ctx: CheckContext, state) -> LayerResult:
        f = self.features(ctx, state)
        x = np.fromiter((f[k] for k in FEATURES), dtype=float, count=len(FEATURES))
        p = self.model.score(x)
        active = [k for k in FEATURES if (f[k] > 0 if k in BINARY else f[k] >= 0.5)]
        detail = f"p={p:.4f}; " + (", ".join(active) if active else "familiar pattern")
        res = LayerResult(self.name, probability=p)
        res.reasons.append(ReasonTrace(self.name, "behavior_score", detail, p))
        return res

    def commit(self, ctx: CheckContext, decision: Decision, state) -> None:
        agent = str(ctx.get("agent_id") or ctx.cart.agent_id)
        state.add_ts(f"l4:agent:{agent}", ctx.now)
        state.incr(f"l4:intent:{ctx.intent.mandate_id}", 1)
        if decision.action is not Action.APPROVE:
            return
        user, cart = ctx.intent.user_id, ctx.cart.cart
        state.incr(_k(user, "n"), 1)
        state.sadd(_k(user, "dev"), str(ctx.get("device_id", "")))
        state.sadd(_k(user, "ip"), str(ctx.get("ip", "")))
        state.sadd(_k(user, "geo"), str((ctx.get("geo") or {}).get("country", "")))
        state.sadd(_k(user, "agent"), agent)
        state.sadd(_k(user, "merchant"), cart.merchant_id)
        for i in cart.items:
            state.sadd(_k(user, "cat"), i.category)
        state.push(_k(user, "log_amount"), math.log1p(ctx.amount_cents), self.history_len)
        state.incr(_k(user, f"h{int(ctx.now // 3600 % 24)}"), 1)
