"""Shared fixtures for M3: small labelled data, a small leaderboard config, synthetic CSVs."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="session")
def xy():
    """Small separable-ish binary problem with 10% positives."""
    rng = np.random.default_rng(3)
    n = 1500
    y = (rng.random(n) < 0.1).astype(int)
    X = rng.normal(size=(n, 6))
    X[:, 0] += 2.0 * y
    X[:, 1] -= 1.5 * y
    return X, y


@pytest.fixture
def small_cfg(tmp_path):
    """A leaderboard config small enough for tests; ULB and PaySim paths point at nothing."""
    from fraudlab.eval.leaderboard import load_config

    return load_config(
        overrides={
            "simulator": {
                "overrides": {
                    "days": 4,
                    "entities": {"n_customers": 1500, "n_merchants": 200},
                    "attacks": {
                        "card_testing": {"campaigns": 8},
                        "account_takeover": {"incidents": 8},
                        "device_ring": {"rings": 2},
                        "merchant_collusion": {"merchants": 1},
                    },
                },
                "min_events": 1000,
            },
            "ulb_path": str(tmp_path / "absent_ulb.csv"),
            "paysim_path": str(tmp_path / "absent_paysim.csv"),
            "search": {"n_configs": 2},
            "bootstrap": {"n_resamples": 60},
            "rank_stability": {"n_resamples": 30},
            "coverage_check": {"trials": 5, "n": 800, "n_resamples": 100, "population": 50_000},
            "contract_check_rows": 600,
        }
    )


def _ulb_like(n: int, seed: int) -> pd.DataFrame:
    from fraudlab.data.ulb import make_ulb_standin

    return make_ulb_standin(n_rows=n, n_fraud=n // 25, seed=seed)


def _paysim_like(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    types = np.array(["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"])
    kind = types[rng.integers(0, 5, n)]
    amount = np.round(np.exp(rng.normal(7, 1.2, n)), 2)
    old_org = np.round(amount * rng.uniform(0.5, 3, n), 2)
    fraud = (np.isin(kind, ["CASH_OUT", "TRANSFER"]) & (rng.random(n) < 0.08)).astype(int)
    new_org = np.where(fraud == 1, 0.0, np.maximum(old_org - amount, 0))
    old_dest = np.round(rng.uniform(0, 5000, n), 2)
    new_dest = np.where(fraud == 1, old_dest, old_dest + amount)
    return pd.DataFrame(
        {
            "step": np.sort(rng.integers(1, 200, n)),
            "type": kind,
            "amount": amount,
            "nameOrig": [f"C{i}" for i in range(n)],
            "oldbalanceOrg": old_org,
            "newbalanceOrig": new_org,
            "nameDest": [("M" if k == "PAYMENT" else "C") + str(i) for i, k in enumerate(kind)],
            "oldbalanceDest": old_dest,
            "newbalanceDest": new_dest,
            "isFraud": fraud,
            "isFlaggedFraud": 0,
        }
    )


@pytest.fixture
def real_like_files(tmp_path):
    """Tiny CSVs with the ULB and PaySim column layouts (synthetic, for the loader paths)."""
    ulb = tmp_path / "creditcard.csv"
    paysim = tmp_path / "paysim.csv"
    _ulb_like(3000, 5).to_csv(ulb, index=False)
    _paysim_like(3000, 6).to_csv(paysim, index=False)
    return ulb, paysim
