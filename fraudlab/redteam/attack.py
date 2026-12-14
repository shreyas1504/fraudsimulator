"""A query-counted black-box attacker: random search plus local perturbation, under constraints.

The attacker sees the model's score for each candidate it submits (score-based black box). Each
scored feature row costs one query, so a candidate split into ``k`` parts costs ``k``; a split
evades only when every part scores at or below the threshold (rows are flagged strictly above
it). The original transaction's score comes from one baseline call that is not charged to the
budget: rows the model already misses are not attacked and never count as evasions.

All transactions are attacked in lockstep, one batched model call per step, so the run is fast and
deterministic for a fixed seed. Evasion at a budget ``Q`` is read off the query count at the first
success, so a smaller budget is exactly a prefix of a larger one.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from fraudlab.redteam.constraints import Constraints, FeatureLayout, apply_batch, check_params

ScoreFn = Callable[[np.ndarray], np.ndarray]


def threshold_at_fpr(legit_scores: np.ndarray, fpr: float) -> float:
    """Lowest observed score that flags (strictly above) at most ``fpr`` of legitimate rows."""
    s = np.sort(np.asarray(legit_scores, dtype=float))[::-1]
    i = int(np.floor(fpr * len(s) + 1e-9))
    return float(s[i]) if i < len(s) else -np.inf


@dataclass
class AttackResult:
    detected0: np.ndarray  # flagged before the attack
    first_evasion: np.ndarray  # queries used at the first success (inf if none)
    queries: np.ndarray  # queries used per transaction
    params: np.ndarray  # (n, 4): f, h, category index, k of the evading candidate (nan if none)
    evasive_rows: np.ndarray  # feature rows of every part of every successful candidate
    violations: int = 0  # candidates outside the constraints (must be 0)
    trace: list[tuple[int, float, float, str, int, np.ndarray]] = field(default_factory=list)


def attack(
    score_fn: ScoreFn,
    X: np.ndarray,
    threshold: float,
    layout: FeatureLayout,
    cons: Constraints,
    budget: int,
    seed: int,
    mode: str = "search",
    p_random: float = 0.3,
    step_f: float = 0.04,
    step_h: float = 1.0,
    p_switch: float = 0.25,
    trace: bool = False,
) -> AttackResult:
    if mode not in ("search", "random"):
        raise ValueError(f"unknown attack mode {mode!r}")
    X = np.atleast_2d(np.asarray(X, dtype=float))
    n = len(X)
    rng = np.random.default_rng(seed)
    s0 = np.asarray(score_fn(X), dtype=float)
    detected0 = s0 > threshold

    orig_idx = layout.category_index(X)
    allowed = [
        [layout.categories.index(c) for c in cons.allowed(layout.categories[i])] for i in orig_idx
    ]
    width = max(len(a) for a in allowed) if n else 1
    allowed_m = np.array([a + [a[0]] * (width - len(a)) for a in allowed], dtype=int).reshape(
        n, width
    )
    n_allowed = np.array([len(a) for a in allowed], dtype=int)

    best = np.column_stack([np.ones(n), np.zeros(n), orig_idx, np.ones(n)]).astype(float)
    best_score = s0.copy()
    remaining = np.full(n, int(budget), dtype=int)
    queries = np.zeros(n, dtype=int)
    first = np.full(n, np.inf)
    params = np.full((n, 4), np.nan)
    evasive: list[np.ndarray] = []
    violations = 0
    log: list[tuple[int, float, float, str, int, np.ndarray]] = []
    active = detected0 & (remaining > 0)

    lo, hi = 1.0 - cons.amount_rel, 1.0 + cons.amount_rel
    H, K = cons.max_hour_shift, cons.max_parts
    while active.any():
        ids = np.flatnonzero(active)
        m = len(ids)
        # fresh random candidates
        f = rng.uniform(lo, hi, m)
        h = rng.uniform(-H, H, m)
        cat = allowed_m[ids, np.floor(rng.random(m) * n_allowed[ids]).astype(int)]
        k = rng.integers(1, K + 1, m)
        if mode == "search":
            local = rng.random(m) >= p_random
            b = best[ids]
            f = np.where(local, np.clip(b[:, 0] + rng.normal(0, step_f, m), lo, hi), f)
            h = np.where(local, np.clip(b[:, 1] + rng.normal(0, step_h, m), -H, H), h)
            keep_cat = local & (rng.random(m) >= p_switch)
            keep_k = local & (rng.random(m) >= p_switch)
            cat = np.where(keep_cat, b[:, 2].astype(int), cat)
            k = np.where(keep_k, b[:, 3].astype(int), k)
        k = np.minimum(k, remaining[ids])

        rows, owner = apply_batch(layout, X[ids], f, h, cat, k)
        scores = np.asarray(score_fn(rows), dtype=float)
        worst = np.full(m, -np.inf)
        np.maximum.at(worst, owner, scores)

        for j in range(m):
            i = ids[j]
            mcc, orig = layout.categories[int(cat[j])], layout.categories[int(orig_idx[i])]
            if not check_params(cons, orig, f[j], h[j], mcc, int(k[j])):
                violations += 1
            if trace:
                log.append((int(i), float(f[j]), float(h[j]), mcc, int(k[j]), rows[owner == j]))
        queries[ids] += k
        remaining[ids] -= k
        ok = worst <= threshold
        if ok.any():
            won = ids[ok]
            first[won] = queries[won]
            params[won] = np.column_stack([f[ok], h[ok], cat[ok], k[ok]])
            evasive.append(rows[np.isin(owner, np.flatnonzero(ok))])
        better = worst < best_score[ids]
        best[ids[better]] = np.column_stack([f, h, cat, k])[better]
        best_score[ids[better]] = worst[better]
        active[ids[ok]] = False
        active &= remaining > 0

    return AttackResult(
        detected0=detected0,
        first_evasion=first,
        queries=queries,
        params=params,
        evasive_rows=np.vstack(evasive) if evasive else np.empty((0, X.shape[1])),
        violations=violations,
        trace=log,
    )


def evaded_within(res: AttackResult, budget: int) -> np.ndarray:
    """Per transaction: flagged before the attack and evaded within ``budget`` queries."""
    return res.detected0 & (res.first_evasion <= budget)


def evasion_curve(res: AttackResult, budgets: Sequence[int]) -> dict[int, float]:
    n = len(res.detected0)
    return {int(q): float(evaded_within(res, q).sum() / n) if n else 0.0 for q in budgets}


def summary(res: AttackResult) -> dict[str, Any]:
    ok = np.isfinite(res.first_evasion)
    return {
        "n": len(res.detected0),
        "detected_before_attack": int(res.detected0.sum()),
        "evaded": int(ok.sum()),
        "queries_used": int(res.queries.sum()),
        "violations": int(res.violations),
        "median_queries_to_evade": float(np.median(res.first_evasion[ok])) if ok.any() else None,
        "split_share_of_evasions": float(np.mean(res.params[ok, 3] > 1)) if ok.any() else None,
    }
