"""M5 feedback loop: a flagging model that only learns from the labels its own alerts produce.

Events are cut by time into ``warmup_blocks + rounds`` equal blocks. The legacy model is trained
on the warm-up block with full labels (an old, fully labelled history). Then, each round:

1. the current model scores the round's events and flags the top ``flag_rate`` (analysts review
   all of them: propensity 1);
2. the exploration arm reviews each unflagged event independently with probability
   ``explore_rate`` (propensity known exactly);
3. every unreviewed fraud later becomes a chargeback with probability ``chargeback_q``; it is
   visible from the next round on;
4. the model is refitted on everything seen so far, with label 1 for frauds found by review or
   chargeback and 0 for every other event (the usual practice that bakes the bias in).

Only ``LoopResult.observed`` may feed an estimator; ``LoopResult.y`` is the oracle truth.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from fraudlab.bias.ipw import Observed


@dataclass(frozen=True)
class LoopSettings:
    rounds: int = 10
    warmup_blocks: int = 1
    flag_rate: float = 0.01
    explore_rate: float = 0.01
    chargeback_q: float = 0.30

    def __post_init__(self) -> None:
        if self.rounds < 1 or self.warmup_blocks < 1:
            raise ValueError("need at least one round and one warm-up block")
        if not 0 < self.flag_rate < 1:
            raise ValueError("flag_rate must be in (0, 1)")
        if not 0 < self.explore_rate <= 1:
            raise ValueError("explore_rate must be in (0, 1]: IPW needs a positive propensity")
        if not 0 <= self.chargeback_q <= 1:
            raise ValueError("chargeback_q must be in [0, 1]")


@dataclass
class LoopResult:
    observed: Observed
    y: np.ndarray  # oracle truth for the evaluated events (never passed to estimators)
    round_index: np.ndarray
    refits: int


def _model() -> Pipeline:
    return Pipeline([("scale", StandardScaler()), ("lr", LogisticRegression(max_iter=300))])


def _fit(X: np.ndarray, labels: np.ndarray) -> Pipeline | None:
    if labels.min() == labels.max():
        return None  # one class only: keep the previous model
    return _model().fit(X, labels)


def run_feedback_loop(
    X: np.ndarray,
    y: np.ndarray,
    t: np.ndarray,
    settings: LoopSettings,
    rng: np.random.Generator,
) -> LoopResult:
    X = np.asarray(X, float)
    y = np.asarray(y, int)
    order = np.argsort(np.asarray(t), kind="mergesort")
    blocks = np.array_split(order, settings.warmup_blocks + settings.rounds)
    warm = np.concatenate(blocks[: settings.warmup_blocks])

    known = np.zeros(len(y), int)  # labels the bank knows (1 = confirmed fraud)
    known[warm] = y[warm]
    history = [warm]
    model = _fit(X[warm], y[warm])
    if model is None:
        raise ValueError("the warm-up block needs both classes to train the legacy model")

    parts: dict[str, list[np.ndarray]] = {
        k: [] for k in ("idx", "flagged", "explored", "prop", "label", "cb", "round")
    }
    pending_cb: np.ndarray = np.empty(0, int)
    refits = 0
    for r, idx in enumerate(blocks[settings.warmup_blocks :]):
        n = len(idx)
        scores = model.predict_proba(X[idx])[:, 1]
        k = int(np.ceil(settings.flag_rate * n))
        flagged = np.zeros(n, bool)
        flagged[np.argsort(-scores, kind="mergesort")[:k]] = True
        explored = ~flagged & (rng.random(n) < settings.explore_rate)
        reviewed = flagged | explored
        prop = np.where(flagged, 1.0, settings.explore_rate)
        label = np.where(reviewed, y[idx], -1)
        cb = ~reviewed & (y[idx] == 1) & (rng.random(n) < settings.chargeback_q)

        # what the bank knows after this round: review labels now, chargebacks from next round
        known[pending_cb] = 1
        known[idx[reviewed & (y[idx] == 1)]] = 1
        pending_cb = idx[cb]
        history.append(idx)
        seen = np.concatenate(history)
        refit = _fit(X[seen], known[seen])
        model = refit or model
        refits += 1

        for key, val in (
            ("idx", idx),
            ("flagged", flagged),
            ("explored", explored),
            ("prop", prop),
            ("label", label),
            ("cb", cb),
            ("round", np.full(n, r)),
        ):
            parts[key].append(val)

    cat = {k: np.concatenate(v) for k, v in parts.items()}
    obs = Observed(cat["flagged"], cat["explored"], cat["prop"], cat["label"], cat["cb"])
    return LoopResult(obs, y[cat["idx"]], cat["round"].astype(int), refits)
