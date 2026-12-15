"""Worker pools must not fork a process that has started XGBoost's OpenMP threads.

On Linux, Python 3.12 starts pool workers with ``fork``. A child forked after XGBoost has run in the
parent deadlocks inside OpenMP and never returns: CI's gate and `make reproduce` hung for 6 hours on
the X6 experiment. macOS defaults to ``spawn``, which is why it never showed up locally. Every pool
in the product experiments goes through one helper that pins ``spawn``.
"""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np

from agentguard.bench.pool import process_pool

ROOT = Path(__file__).resolve().parents[3]


def _fit_and_score(seed: int) -> float:
    import xgboost as xgb

    rng = np.random.default_rng(seed)
    x = rng.random((2000, 4))
    y = (x[:, 0] > 0.5).astype(int)
    model = xgb.XGBClassifier(n_estimators=10, max_depth=2).fit(x, y)
    return float(model.predict_proba(x[:1])[0, 1])


def test_the_pool_starts_workers_with_spawn():
    with process_pool(1) as pool:
        assert pool._mp_context.get_start_method() == "spawn"


def test_a_pool_started_after_xgboost_ran_in_the_parent_finishes():
    _fit_and_score(0)  # starts OpenMP threads in this process, as fit_dev does before the pool
    with process_pool(2) as pool:
        out = [f.result(timeout=120) for f in [pool.submit(_fit_and_score, s) for s in (1, 2)]]
    assert all(0.0 <= p <= 1.0 for p in out)


def test_no_product_experiment_builds_a_pool_without_the_helper():
    offenders = []
    for path in sorted((ROOT / "experiments").glob("x*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call):
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name in {"ProcessPoolExecutor", "Pool"}:
                    offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == [], f"use agentguard.bench.pool.process_pool instead: {offenders}"
