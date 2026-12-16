"""The serving model: a standardised logistic regression over the M2 online features plus two
event fields. Pure Python at request time; the weights live in ``api/model.json`` (written by
``python -m api.bench``)."""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

MODEL_PATH = Path(__file__).with_name("model.json")
FEATURES = (
    "card_tx_count_1h",
    "card_tx_count_24h",
    "card_distinct_devices_24h",
    "amount_vs_card_median_30d",
    "log_amount",
    "is_ecom",
)


def feature_row(event: dict[str, Any], online: dict[str, Any]) -> dict[str, float]:
    """Model inputs for one event. A card with no 30-day history has a neutral amount ratio of 1."""
    ratio = online["amount_vs_card_median_30d"]
    return {
        "card_tx_count_1h": float(online["card_tx_count_1h"]),
        "card_tx_count_24h": float(online["card_tx_count_24h"]),
        "card_distinct_devices_24h": float(online["card_distinct_devices_24h"]),
        "amount_vs_card_median_30d": 1.0 if ratio is None else float(ratio),
        "log_amount": math.log1p(float(event["amount_cents"])),
        "is_ecom": 1.0 if event["channel"] == "ecom" else 0.0,
    }


@dataclass(frozen=True)
class ServingModel:
    version: str
    features: list[str]
    mean: list[float]
    scale: list[float]
    coef: list[float]
    intercept: float
    train: dict[str, Any]

    def probability(self, row: dict[str, float]) -> float:
        z = self.intercept + sum(
            c * (row[f] - m) / s
            for f, m, s, c in zip(self.features, self.mean, self.scale, self.coef, strict=True)
        )
        return 1.0 / (1.0 + math.exp(-z)) if z >= 0 else math.exp(z) / (1.0 + math.exp(z))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ServingModel:
        return cls(**d)

    @classmethod
    def load(cls, path: str | Path = MODEL_PATH) -> ServingModel:
        return cls.from_dict(json.loads(Path(path).read_text()))

    def save(self, path: str | Path = MODEL_PATH) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n")
