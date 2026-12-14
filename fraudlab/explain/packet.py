"""Facts packet: the only evidence a memo may state, built from the model's SHAP contributions.

Contributions are exact SHAP values on the log-odds scale: TreeSHAP from the model's own booster
for XGBoost and LightGBM, and the closed form ``w_j * z_j`` for the standardised logistic
regression (interventional SHAP against the training mean, which standardisation makes 0).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

MCC_NAMES = {
    "5411": "grocery",
    "5812": "restaurants",
    "5541": "fuel",
    "5999": "online retail",
    "5732": "electronics",
    "4121": "rideshare",
    "6051": "gift cards/crypto",
}

FEATURE_LABELS = {
    "log_amount": "log amount",
    "is_ecom": "e-commerce channel",
    "is_refund": "refund",
    "hour_sin": "hour of day (sine)",
    "hour_cos": "hour of day (cosine)",
    "card_seen_before": "card seen before",
    "new_country_for_card": "new country for card",
    "new_device_for_card": "new device for card",
    "new_ip_for_card": "new IP for card",
    "card_tx_count_1h": "card transactions in the last hour",
    "card_tx_count_24h": "card transactions in the last 24 hours",
    "card_distinct_devices_24h": "distinct devices on card in 24 hours",
    "amount_vs_card_median_30d": "amount vs card 30-day median",
    "has_card_history": "card has 30-day history",
}


def feature_label(name: str) -> str:
    """Human-readable label for a model feature (unique per feature)."""
    if name in FEATURE_LABELS:
        return FEATURE_LABELS[name]
    if name.startswith("mcc_"):
        code = name[4:]
        return f"merchant category {code}" + (f" ({MCC_NAMES[code]})" if code in MCC_NAMES else "")
    return name.replace("_", " ")


def simulator_vocabulary() -> dict[str, str]:
    """Label -> feature for every feature the simulator models can use."""
    names = list(FEATURE_LABELS) + [f"mcc_{c}" for c in MCC_NAMES]
    return {feature_label(n): n for n in names}


@dataclass(frozen=True)
class Factor:
    feature: str
    label: str
    value: float
    contribution: float  # SHAP value, log-odds scale

    @property
    def direction(self) -> str:
        return "raised" if self.contribution > 0 else "lowered"


@dataclass(frozen=True)
class FactsPacket:
    transaction_id: str
    model: str
    score: float
    threshold: float
    amount: float
    action: str
    factors: list[Factor] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> FactsPacket:
        return cls(**{**d, "factors": [Factor(**f) for f in d["factors"]]})

    def factor_by_label(self) -> dict[str, Factor]:
        return {f.label.lower(): f for f in self.factors}


def contributions(det: Any, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(SHAP values (n, d), base value (n,)) on the log-odds scale."""
    X = np.asarray(X, dtype=float)
    name = getattr(det, "name", "")
    if name == "logreg":
        scale, lr = det.model.named_steps["scale"], det.model.named_steps["lr"]
        phi = lr.coef_[0] * scale.transform(X)
        return phi, np.full(len(X), float(lr.intercept_[0]))
    if name == "xgboost":
        import xgboost as xgb

        out = det.model.get_booster().predict(xgb.DMatrix(X), pred_contribs=True)
        return out[:, :-1].astype(float), out[:, -1].astype(float)
    if name == "lightgbm":
        out = np.asarray(det.model.booster_.predict(X, pred_contrib=True), dtype=float)
        return out[:, :-1], out[:, -1]
    raise ValueError(f"no exact SHAP contributions for model {name!r}")


def build_packets(
    det: Any,
    X: np.ndarray,
    ids: list[str],
    amounts: np.ndarray,
    feature_names: list[str],
    threshold: float,
    k: int = 5,
    model_name: str | None = None,
) -> list[FactsPacket]:
    """One packet per row: score, threshold, amount, action and the top-k factors by |SHAP|."""
    X = np.asarray(X, dtype=float)
    scores = det.predict_proba(X)[:, 1]
    phi, _ = contributions(det, X)
    out = []
    for i in range(len(X)):
        order = np.argsort(-np.abs(phi[i]), kind="mergesort")[:k]
        factors = [
            Factor(
                feature=feature_names[j],
                label=feature_label(feature_names[j]),
                value=round(float(X[i, j]), 6),
                contribution=round(float(phi[i, j]), 6),
            )
            for j in order
        ]
        s = float(scores[i])
        out.append(
            FactsPacket(
                transaction_id=ids[i],
                model=model_name or getattr(det, "name", "model"),
                score=round(s, 6),
                threshold=round(float(threshold), 6),
                amount=round(float(amounts[i]), 2),
                action="review" if s > threshold else "approve",
                factors=factors,
            )
        )
    return out
