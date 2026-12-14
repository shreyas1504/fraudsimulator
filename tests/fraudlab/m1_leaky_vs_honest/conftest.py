"""Shared fixtures: a small, fast synthetic stand-in with the ULB shape."""

from __future__ import annotations

import pytest

from fraudlab.data.ulb import make_ulb_standin


@pytest.fixture(scope="session")
def small_df():
    # Higher fraud count than ULB so the small test splits always hold positives.
    return make_ulb_standin(n_rows=30_000, n_fraud=300, seed=7)


@pytest.fixture(scope="session")
def honest_result(small_df):
    from fraudlab.eval.honest import run_honest

    return run_honest(small_df, seed=42)


@pytest.fixture(scope="session")
def ablation_result(small_df):
    from fraudlab.eval.ablation import run_ablation

    return run_ablation(small_df, seed=42)
