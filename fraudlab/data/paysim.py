"""PaySim mobile-money transactions: loader and features (the file is never committed).

The file (``data/raw/PS_20174392719_1491204439457_log.csv``, 6,362,620 rows) is licence-
restricted: it is obtained by hand (``python scripts/download_data.py verify paysim``).

Features use only what a payment system sees when the transaction arrives: type, amount and the
balances before and after. ``isFlaggedFraud`` is PaySim's own rule output and is excluded, as
are the account names except for the merchant flag of the destination. The balance-error
features are the well-known PaySim artefact (frauds empty the origin account); they are kept
because they are visible at transaction time, and the artefact is listed as a limitation.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = [
    "step",
    "type",
    "amount",
    "nameOrig",
    "oldbalanceOrg",
    "newbalanceOrig",
    "nameDest",
    "oldbalanceDest",
    "newbalanceDest",
    "isFraud",
    "isFlaggedFraud",
]
TYPES = ("CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER")


def load_paysim(path: str | Path) -> pd.DataFrame:
    """Load the PaySim CSV; fails with a clear message when it is absent or malformed."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"{p} not found. PaySim needs a free Kaggle login and is never redistributed: "
            "download it by hand, then run `python scripts/download_data.py verify paysim`."
        )
    frame = pd.read_csv(p)
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"{p} is missing columns {missing}")
    return frame[COLUMNS].reset_index(drop=True)


def paysim_features(frame: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    amount = frame["amount"].to_numpy(float)
    cols: dict[str, np.ndarray] = {
        "log_amount": np.log1p(amount),
        "oldbalanceOrg": frame["oldbalanceOrg"].to_numpy(float),
        "newbalanceOrig": frame["newbalanceOrig"].to_numpy(float),
        "oldbalanceDest": frame["oldbalanceDest"].to_numpy(float),
        "newbalanceDest": frame["newbalanceDest"].to_numpy(float),
        "error_balance_orig": (frame["newbalanceOrig"] + frame["amount"] - frame["oldbalanceOrg"])
        .to_numpy(float),
        "error_balance_dest": (
            frame["oldbalanceDest"] + frame["amount"] - frame["newbalanceDest"]
        ).to_numpy(float),
        "dest_is_merchant": frame["nameDest"].astype(str).str.startswith("M").to_numpy(float),
    }
    for t in TYPES:
        cols[f"type_{t}"] = (frame["type"] == t).to_numpy(float)
    names = list(cols)
    return np.column_stack([cols[n] for n in names]), names


def subsample_train(
    train_idx: np.ndarray, y: np.ndarray, legit_per_fraud: int, seed: int
) -> np.ndarray:
    """Amendment A1 of the M3 pre-registration: every training fraud plus ``legit_per_fraud``
    random legitimate training rows per fraud (all of them if there are fewer). Applied to the
    training part only, after the time split; the original row order is kept."""
    tr = np.asarray(train_idx)
    legit_pos = np.flatnonzero(y[tr] == 0)
    n_fraud = len(tr) - len(legit_pos)
    k = min(len(legit_pos), int(legit_per_fraud) * n_fraud)
    keep = y[tr] == 1
    keep[np.random.default_rng(seed).choice(legit_pos, size=k, replace=False)] = True
    return tr[keep]
