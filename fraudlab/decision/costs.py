"""Expected and realised costs of approve / step-up / decline (docs/PLAN.md, "Three-way decision").

With fraud probability ``p``, amount ``A`` in currency units and ``CostConfig`` (c_r review,
c_f good-customer friction, c_d false decline, s step-up catch rate):

    approve : p * A
    step_up : c_r + (1 - p) * c_f + p * (1 - s) * A
    decline : (1 - p) * c_d

Realised cost replaces ``p`` by the true label ``y``; the step-up's catch is taken in
expectation (a caught fraud costs nothing, a missed one costs ``A``), so realised costs are
deterministic given the labels.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from contracts.policy import CostConfig

ROOT = Path(__file__).resolve().parents[2]
COSTS_PATH = ROOT / "configs" / "lab" / "costs.yaml"
ACTIONS = ("approve", "step_up", "decline")  # action codes 0, 1, 2
APPROVE, STEP_UP, DECLINE = 0, 1, 2


def load_costs(path: str | Path | None = None, **overrides: float) -> CostConfig:
    raw = yaml.safe_load(Path(path or COSTS_PATH).read_text())
    raw.update(overrides)
    return CostConfig(
        review_cost=float(raw["review_cost"]),
        friction_cost=float(raw["friction_cost"]),
        decline_cost=float(raw["decline_cost"]),
        step_up_catch_rate=float(raw["step_up_catch_rate"]),
        currency=str(raw.get("currency", "USD")),
    )


def expected_costs(p: np.ndarray, amount: np.ndarray, cost: CostConfig) -> dict[str, np.ndarray]:
    p = np.clip(np.asarray(p, float), 0.0, 1.0)
    a = np.asarray(amount, float)
    return {
        "approve": p * a,
        "step_up": cost.review_cost
        + (1 - p) * cost.friction_cost
        + p * (1 - cost.step_up_catch_rate) * a,
        "decline": (1 - p) * cost.decline_cost,
    }


def cheapest(p: np.ndarray, amount: np.ndarray, cost: CostConfig) -> np.ndarray:
    """Action code of the lowest expected cost per row (ties: the gentler action)."""
    ec = expected_costs(p, amount, cost)
    stacked = np.vstack([ec[a] for a in ACTIONS])
    return np.argmin(stacked, axis=0)


def action_costs(y: np.ndarray, amount: np.ndarray, cost: CostConfig) -> np.ndarray:
    """Realised cost of each action for each row: shape (n, 3) in ACTIONS order."""
    y = np.asarray(y, float)
    a = np.asarray(amount, float)
    return np.column_stack(
        [
            y * a,
            cost.review_cost + (1 - y) * cost.friction_cost + y * (1 - cost.step_up_catch_rate) * a,
            (1 - y) * cost.decline_cost,
        ]
    )


def realized_costs(
    actions: np.ndarray, y: np.ndarray, amount: np.ndarray, cost: CostConfig
) -> np.ndarray:
    table = action_costs(y, amount, cost)
    return table[np.arange(len(table)), np.asarray(actions, int)]
