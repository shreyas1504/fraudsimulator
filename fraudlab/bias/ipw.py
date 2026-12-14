"""M5 estimators of the fraud rate and of the flagging model's recall from partial labels.

``Observed`` holds only what the bank can know: which events were flagged or explored (and so
reviewed), the known review propensity, the review label (``-1`` for unreviewed events) and which
unreviewed events came back as chargebacks. Construction refuses a label on an unreviewed event,
so no estimator can read ground truth it should not see.

Estimators (pre-registration ``docs/preregistration/m5-selection-bias.md``):

- ``naive``: frauds found by review / all events (unreviewed treated as legitimate).
- ``naive_chargebacks``: (frauds found by review + chargebacks) / all events.
- ``ipw``: Horvitz-Thompson, sum over reviewed events of label / propensity, / all events.
- ``ipw_clipped``: as ``ipw`` with weights 1/propensity capped at a percentile (default 99th)
  of the reviewed events' weights.
- ``ipw_self_normalized``: Hajek, sum(label / p) / sum(1 / p) over reviewed events.

Recall of the flagging model = flagged frauds / all frauds. Flagged events are always reviewed,
so the numerator is known; each estimator supplies its own estimate of all frauds.

Every estimate is a ratio of weighted sums, so a bootstrap resample is a vector of counts. Only
events carrying information (reviewed or chargeback) need their own count; all other events
form one bucket that matters only through the total, so ``bootstrap_cis`` draws a compact
multinomial (one cell per informative event plus one for the rest), exactly equivalent to
resampling all events with replacement.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

ESTIMATORS = ("naive", "naive_chargebacks", "ipw", "ipw_clipped", "ipw_self_normalized")
TARGETS = ("fraud_rate", "recall")


@dataclass(frozen=True)
class Observed:
    flagged: np.ndarray
    explored: np.ndarray
    propensity: np.ndarray
    label: np.ndarray  # 0/1 for reviewed events, -1 otherwise
    chargeback: np.ndarray
    n_total: int | None = None  # events represented (>= len when only informative rows are kept)

    def __post_init__(self) -> None:
        f = np.asarray(self.flagged, bool)
        e = np.asarray(self.explored, bool)
        p = np.asarray(self.propensity, float)
        lab = np.asarray(self.label, int)
        cb = np.asarray(self.chargeback, bool)
        object.__setattr__(self, "flagged", f)
        object.__setattr__(self, "explored", e)
        object.__setattr__(self, "propensity", p)
        object.__setattr__(self, "label", lab)
        object.__setattr__(self, "chargeback", cb)
        if not (len(f) == len(e) == len(p) == len(lab) == len(cb)):
            raise ValueError("Observed arrays must have the same length")
        reviewed = f | e
        if (f & e).any():
            raise ValueError("an event cannot be both flagged and explored")
        if (lab[~reviewed] != -1).any():
            raise ValueError("labels of unreviewed events must be hidden (-1)")
        if not np.isin(lab[reviewed], (0, 1)).all():
            raise ValueError("reviewed events need a 0/1 label")
        if ((p[reviewed] <= 0) | (p[reviewed] > 1)).any():
            raise ValueError("review propensities must be in (0, 1]")
        if (cb & reviewed).any():
            raise ValueError("a chargeback can only come from an unreviewed event")
        if self.n_total is not None and self.n_total < len(f):
            raise ValueError("n_total is smaller than the rows held")

    @property
    def reviewed(self) -> np.ndarray:
        return self.flagged | self.explored

    @property
    def size(self) -> int:
        return len(self.flagged) if self.n_total is None else int(self.n_total)

    def take(self, idx: np.ndarray) -> Observed:
        return Observed(
            self.flagged[idx],
            self.explored[idx],
            self.propensity[idx],
            self.label[idx],
            self.chargeback[idx],
        )

    def informative(self) -> Observed:
        """Only reviewed and chargeback rows, remembering how many events they stand for."""
        keep = self.reviewed | self.chargeback
        sub = self.take(np.flatnonzero(keep))
        return Observed(
            sub.flagged, sub.explored, sub.propensity, sub.label, sub.chargeback, self.size
        )


def truth(y: np.ndarray, flagged: np.ndarray) -> dict[str, float]:
    """Oracle reference (all labels): the quantities every estimator targets."""
    y = np.asarray(y, int)
    n_fraud = y.sum()
    recall = float(np.sum(y * np.asarray(flagged, bool)) / n_fraud) if n_fraud else float("nan")
    return {"fraud_rate": float(y.mean()), "recall": recall}


def _sums(obs: Observed, counts: np.ndarray, n_total: np.ndarray, cap: float) -> dict[str, Any]:
    """Weighted sums for one or many resamples (``counts`` shape (n,) or (B, n))."""
    rev = obs.reviewed
    fraud_rev = (rev & (obs.label == 1)).astype(float)
    w = np.where(rev, 1.0 / obs.propensity, 0.0)
    w_clip = np.minimum(w, cap)
    flagged_fraud = (obs.flagged & (obs.label == 1)).astype(float)
    return {
        "n": n_total,
        "flagged_fraud": counts @ flagged_fraud,
        "found": counts @ fraud_rev,
        "chargebacks": counts @ obs.chargeback.astype(float),
        "ht": counts @ (w * fraud_rev),
        "ht_clip": counts @ (w_clip * fraud_rev),
        "w_sum": counts @ w,
    }


def _ratio(a, b):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    return np.divide(a, b, out=np.full(np.broadcast(a, b).shape, np.nan), where=b != 0)


def _from_sums(s: dict[str, Any]) -> dict[str, dict[str, Any]]:
    n = s["n"]
    rate = {
        "naive": _ratio(s["found"], n),
        "naive_chargebacks": _ratio(s["found"] + s["chargebacks"], n),
        "ipw": _ratio(s["ht"], n),
        "ipw_clipped": _ratio(s["ht_clip"], n),
        "ipw_self_normalized": _ratio(s["ht"], s["w_sum"]),
    }
    recall = {e: _ratio(s["flagged_fraud"], rate[e] * n) for e in ESTIMATORS}
    return {"fraud_rate": rate, "recall": recall}


def weight_cap(obs: Observed, clip_percentile: float = 99.0) -> float:
    rev = obs.reviewed
    if not rev.any():
        return np.inf
    return float(np.percentile(1.0 / obs.propensity[rev], clip_percentile))


def estimate(obs: Observed, clip_percentile: float = 99.0) -> dict[str, dict[str, float]]:
    """Point estimates of the fraud rate and recall for every estimator."""
    s = _sums(obs, np.ones(len(obs.flagged)), obs.size, weight_cap(obs, clip_percentile))
    out = _from_sums(s)
    return {t: {e: float(v) for e, v in out[t].items()} for t in TARGETS}


def bootstrap_cis(
    obs: Observed,
    n_resamples: int,
    rng: np.random.Generator,
    alpha: float = 0.05,
    clip_percentile: float = 99.0,
) -> dict[str, dict[str, tuple[float, float]]]:
    """Percentile bootstrap CIs, resampling events with replacement (compact multinomial).

    The clipping cap is held at its full-sample value, so the clipped estimator's interval
    reflects sampling noise of the labels, not of the cap.
    """
    cap = weight_cap(obs, clip_percentile)
    inf = obs.informative()
    n_info, n = len(inf.flagged), inf.size
    probs = np.r_[np.full(n_info, 1.0 / n), (n - n_info) / n]
    counts = rng.multinomial(n, probs, size=n_resamples)[:, :n_info].astype(float)
    est = _from_sums(_sums(inf, counts, np.full(n_resamples, float(n)), cap))
    q = [100 * alpha / 2, 100 * (1 - alpha / 2)]
    out: dict[str, dict[str, tuple[float, float]]] = {}
    for t in TARGETS:
        out[t] = {}
        for e in ESTIMATORS:
            v = est[t][e]
            v = v[np.isfinite(v)]
            lo, hi = np.percentile(v, q) if len(v) else (np.nan, np.nan)
            out[t][e] = (float(lo), float(hi))
    return out


def _bootstrap_stat(values: np.ndarray, stat, n_resamples: int, rng: np.random.Generator):
    n = len(values)
    samples = np.array([stat(values[rng.integers(0, n, n)]) for _ in range(n_resamples)])
    samples = samples[np.isfinite(samples)]
    if not len(samples):
        return None, None
    lo, hi = np.percentile(samples, [2.5, 97.5])
    return float(lo), float(hi)


def summarize(
    reps: list[dict[str, Any]], n_resamples: int, rng: np.random.Generator
) -> dict[str, dict[str, dict[str, Any]]]:
    """Bias, CI coverage and variance ratio (vs naive) across repetitions, with bootstrap CIs.

    Each rep holds ``truth[target]``, ``estimate[target][estimator]`` and
    ``ci[target][estimator] = (lo, hi)``. Bias is the mean relative error (estimate - truth) /
    truth. Variance ratio = variance of the estimator's values across repetitions / that of the
    naive estimator (``None`` when the naive variance is zero).
    """
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for t in TARGETS:
        tv = np.array([r["truth"][t] for r in reps], float)
        naive = np.array([r["estimate"][t]["naive"] for r in reps], float)
        out[t] = {}
        for e in ESTIMATORS:
            ev = np.array([r["estimate"][t][e] for r in reps], float)
            rel = (ev - tv) / tv
            covered = np.array(
                [r["ci"][t][e][0] <= r["truth"][t] <= r["ci"][t][e][1] for r in reps], float
            )
            pair = np.column_stack([ev, naive])

            def vr(rows: np.ndarray) -> float:
                d = np.nanvar(rows[:, 1], ddof=1)
                return float(np.nanvar(rows[:, 0], ddof=1) / d) if d > 0 else np.nan

            point_vr = vr(pair)
            vr_lo, vr_hi = (
                _bootstrap_stat(pair, vr, n_resamples, rng)
                if np.isfinite(point_vr)
                else (None, None)
            )
            rb_lo, rb_hi = _bootstrap_stat(rel, np.nanmean, n_resamples, rng)
            out[t][e] = {
                "rel_bias": {
                    "value": float(np.nanmean(rel)),
                    "ci_low": rb_lo,
                    "ci_high": rb_hi,
                    "n": len(reps),
                },
                "coverage": {"value": float(covered.mean()), "n": len(reps)},
                "variance_ratio": {
                    "value": point_vr if np.isfinite(point_vr) else None,
                    "ci_low": vr_lo,
                    "ci_high": vr_hi,
                    "n": len(reps),
                },
                "std": float(np.nanstd(ev, ddof=1)) if len(reps) > 1 else 0.0,
            }
    return out
