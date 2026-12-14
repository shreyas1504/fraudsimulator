"""Run a firewall configuration over a bench split, calibrate it, fit L4.

The X3 protocol (docs/preregistration/x3-eval.md) in reusable pieces:

- ``run_split``: every payment of a split through one firewall, in event-time order, with
  the decision, per-decision wall time and, on request, the cost policy's inputs and the L4
  feature vector;
- ``calibrate``: the lowest step-up threshold (``decision.min_step_up_probability``) whose
  benign confirmations stay within the friction budget on the calibration split, chosen
  offline from one recorded run and then confirmed by real runs (state feedback can move it);
- ``fit_l4``: the behaviour model fitted on the development split only.
"""

from __future__ import annotations

import copy
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from agentguard.bench.generate import BenchSplit, Payment
from agentguard.decision import CostPolicy, stricter
from agentguard.firewall import Firewall, context_from_event
from agentguard.layers.l4_behavior import FEATURES, BehaviorModel
from contracts.policy import Action, Decision


class RecordingPolicy(CostPolicy):
    """A ``CostPolicy`` that remembers the inputs of every decision (p, amount, rule floor)."""

    def __init__(self, inner: CostPolicy) -> None:
        super().__init__(
            inner.cost, min_step_up_probability=inner.min_step_up_probability, version=inner.version
        )
        self.inputs: list[tuple[float, int, Action | None]] = []

    def decide(self, probability: float, amount_cents: int, context: Mapping[str, Any]) -> Decision:
        self.inputs.append((float(probability), int(amount_cents), context.get("floor")))
        return super().decide(probability, amount_cents, context)


def policy_doc(
    base: Mapping[str, Any],
    *,
    threshold: float | None = None,
    l4_weights: Mapping[str, float] | None = None,
    l4_bias: float | None = None,
    enable_rules: Iterable[str] = (),
) -> dict[str, Any]:
    doc = copy.deepcopy(dict(base))
    if threshold is not None:
        doc.setdefault("decision", {})["min_step_up_probability"] = float(threshold)
    if l4_weights is not None:
        doc["l4"]["weights"] = {k: float(v) for k, v in l4_weights.items()}
    if l4_bias is not None:
        doc["l4"]["bias"] = float(l4_bias)
    enable = set(enable_rules)
    for r in doc["l2"]["rules"]:
        if r["id"] in enable:
            r["enabled"] = True
    return doc


def build_firewall(doc: Mapping[str, Any], layers: Sequence[str], split: BenchSplit) -> Firewall:
    return Firewall.from_policy(
        dict(doc), keys=split.key_registry, key_owners=split.key_owners, layers=tuple(layers)
    )


@dataclass
class RunResult:
    actions: list[str]
    latency_ms: list[float]
    inputs: list[tuple[float, int, Action | None]] = field(default_factory=list)
    # (payment index, L4 feature vector) for every payment L4 scored; L1 failures stop the
    # chain first, so L4 is fitted on exactly the payments it decides
    features: list[tuple[int, list[float]]] = field(default_factory=list)

    def decisions(self, payments: Sequence[Payment]) -> dict[tuple[str, int], str]:
        return {
            (p.session.session_id, p.index): a for p, a in zip(payments, self.actions, strict=True)
        }


def context_of(p: Payment) -> dict[str, Any]:
    return context_from_event(p.submission.observed_event(), p.session.observations)


def run_payments(
    fw: Firewall,
    payments: Sequence[Payment],
    *,
    record: bool = False,
    features: bool = False,
) -> RunResult:
    rec = None
    if record:
        rec = fw.policy = RecordingPolicy(fw.policy)
    feats: list[tuple[int, list[float]]] = []
    current = [0]
    if features:
        l4 = next(x for x in fw.layers if x.name == "L4")
        inner = l4.features

        def capture(ctx, state):
            f = inner(ctx, state)
            feats.append((current[0], [float(f[k]) for k in FEATURES]))
            return f

        l4.features = capture
    actions, lat = [], []
    for k, p in enumerate(payments):
        current[0] = k
        ctx = context_of(p)
        t0 = time.perf_counter()
        d = fw.check(p.session.intent, p.submission.cart, ctx)
        lat.append((time.perf_counter() - t0) * 1000.0)
        actions.append(d.action.value)
    return RunResult(actions, lat, rec.inputs if rec else [], feats)


def run_split(
    split: BenchSplit,
    doc: Mapping[str, Any],
    layers: Sequence[str],
    *,
    record: bool = False,
    features: bool = False,
) -> RunResult:
    fw = build_firewall(doc, layers, split)
    return run_payments(fw, split.payments(), record=record, features=features)


# calibration ---------------------------------------------------------------------------------
def offline_actions(
    inputs: Sequence[tuple[float, int, Action | None]], policy: CostPolicy
) -> tuple[np.ndarray, list[Action], list[Action]]:
    """Per payment: p, the action if p is below the threshold, the action if it is not."""
    p = np.array([x[0] for x in inputs], dtype=float)
    low, high = [], []
    for prob, amount, floor in inputs:
        costs = policy.expected_costs(prob, amount)
        best = Action(min(costs, key=lambda k: (costs[k], _sev(k))))
        low.append(stricter(Action.APPROVE, floor) or Action.APPROVE)
        high.append(stricter(best, floor) or best)
    return p, low, high


def _sev(k: str) -> int:
    return {"approve": 0, "step_up": 1, "decline": 2}[k]


def actions_at(p: np.ndarray, low: Sequence[Action], high: Sequence[Action], t: float) -> list[str]:
    return [(lo if pi < t else hi).value for pi, lo, hi in zip(p, low, high, strict=True)]


def threshold_candidates(p: np.ndarray, is_benign: np.ndarray) -> list[float]:
    """0, then just above each distinct benign probability, capped at 1.0 (the policy schema's
    maximum; only a decline floor sets p = 1, so 1.0 means approve unless a rule says otherwise):
    every threshold that changes a benign decision."""
    ps = np.unique(p[is_benign])
    ups = {min(1.0, float(np.nextafter(x, np.inf))) for x in ps}
    return sorted({0.0, 1.0, *ups})


def benign_confirmation_rate(actions: Sequence[str], is_benign: np.ndarray) -> float:
    a = np.asarray(actions)
    n = int(is_benign.sum())
    return float(((a == "step_up") & is_benign).sum() / n * 1000.0) if n else 0.0


@dataclass
class Calibration:
    threshold: float
    offline_rate: float
    confirmed_rate: float | None
    budget_met: bool
    tried: list[dict[str, float]]


def first_within_budget(
    p: np.ndarray,
    low: Sequence[Action],
    high: Sequence[Action],
    is_benign: np.ndarray,
    session_of: np.ndarray,
    budget: float,
    *,
    start: float = 0.0,
    resamples: int = 1000,
    seed: int = 42,
) -> tuple[float, float] | None:
    """The lowest candidate threshold >= ``start`` whose offline benign confirmation rate and
    its bootstrap mean (benign sessions resampled) are both within the budget."""
    n = int(is_benign.sum())
    if n == 0:
        return None
    pb = p[is_benign]
    lo_up = np.array([a is Action.STEP_UP for a in low])[is_benign]
    hi_up = np.array([a is Action.STEP_UP for a in high])[is_benign]
    order = np.argsort(pb, kind="stable")
    ps, cl, ch = pb[order], np.cumsum(lo_up[order]), np.cumsum(hi_up[order])
    cl, ch = np.concatenate([[0], cl]), np.concatenate([[0], ch])
    cands = np.array([t for t in threshold_candidates(p, is_benign) if t >= start])
    below = np.searchsorted(ps, cands, side="left")  # benign payments with p < t
    rates = (cl[below] + (ch[-1] - ch[below])) / n * 1000.0
    for t, rate in zip(cands, rates, strict=True):
        if rate > budget:
            continue
        acts = np.asarray(actions_at(p, low, high, float(t)))
        if _bootstrap_rate(acts, is_benign, session_of, resamples, seed) <= budget:
            return float(t), float(rate)
    return None


def _bootstrap_rate(acts, is_benign, session_of, resamples: int, seed: int) -> float:
    sess = session_of[is_benign]
    conf = (acts[is_benign] == "step_up").astype(float)
    uniq, inv = np.unique(sess, return_inverse=True)
    per_conf = np.bincount(inv, weights=conf, minlength=len(uniq))
    per_pay = np.bincount(inv, minlength=len(uniq)).astype(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(uniq), size=(resamples, len(uniq)))
    return float((per_conf[idx].sum(axis=1) / per_pay[idx].sum(axis=1) * 1000.0).mean())


def calibrate(
    split: BenchSplit,
    doc: Mapping[str, Any],
    layers: Sequence[str],
    budget: float,
    *,
    max_confirm_runs: int = 6,
    resamples: int = 1000,
    seed: int = 42,
) -> Calibration:
    payments = split.payments()
    is_benign = np.array([x.label == "benign" for x in payments])
    session_of = np.array([x.session.session_id for x in payments])
    zero = run_split(split, policy_doc(doc, threshold=0.0), layers, record=True)
    policy = CostPolicy(build_firewall(doc, layers, split).policy.cost)
    p, low, high = offline_actions(zero.inputs, policy)
    tried: list[dict[str, float]] = []
    start = 0.0
    last: tuple[float, float] | None = None
    for _ in range(max_confirm_runs):
        pick = first_within_budget(
            p, low, high, is_benign, session_of, budget, start=start, resamples=resamples, seed=seed
        )
        if pick is None:
            break
        t, rate = pick
        last = pick
        real = run_split(split, policy_doc(doc, threshold=t), layers)
        confirmed = benign_confirmation_rate(real.actions, is_benign)
        tried.append({"threshold": t, "offline_rate": rate, "confirmed_rate": confirmed})
        if confirmed <= budget:
            return Calibration(t, rate, confirmed, True, tried)
        start = float(np.nextafter(t, 2.0))
        if t >= 1.0:
            break
    if last is None:  # rule floors alone exceed the budget: approve unless a rule says otherwise
        t = threshold_candidates(p, is_benign)[-1]
        acts = actions_at(p, low, high, t)
        return Calibration(t, benign_confirmation_rate(acts, is_benign), None, False, tried)
    t, rate = last
    return Calibration(t, rate, tried[-1]["confirmed_rate"], False, tried)


# L4 ------------------------------------------------------------------------------------------
def fit_l4(features: Sequence[Sequence[float]], labels: Sequence[int]) -> BehaviorModel:
    """Logistic fit with balanced class weights (fraud payments are the minority class)."""
    X = np.asarray(features, dtype=float)
    y = np.asarray(labels, dtype=int)
    n, n1 = len(y), int(y.sum())
    if n1 == 0 or n1 == n:
        raise ValueError("fit_l4 needs both classes")
    w = np.where(y == 1, n / (2.0 * n1), n / (2.0 * (n - n1)))
    return BehaviorModel().fit(X, y, sample_weight=w)
