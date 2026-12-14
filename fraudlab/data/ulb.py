"""ULB credit-card fraud data: loader for the real file and a documented synthetic stand-in.

The real file (``data/raw/creditcard.csv``, 284,807 rows, 492 frauds) is licence-restricted:
it is obtained by hand (``python scripts/download_data.py verify ulb``) and never committed.

The stand-in has the same shape so CI can run every experiment without it: a ``Time`` column in
seconds over two days (sorted, with a daily cycle), 28 PCA-like components ``V1..V28`` with
decreasing variance, an ``Amount`` column and a binary ``Class`` with the ULB prior. Anything
measured on it is labelled ``data_kind=simulated``.

Stand-in assumptions (fixed before any experiment ran on it; see the lab notebook):
- frauds follow two tactics, each a shift on six components, with a random per-fraud strength
  (some frauds sit inside the legitimate cloud and are hard to catch);
- the tactic mix drifts over the two days (tactic B becomes more common later), which is why a
  random split looks better than a time-ordered one: it lets the model see future tactics;
- frauds have a "card-testing" share of tiny amounts.
These are modelling choices, not facts about ULB; the size of the split effect on the stand-in
is a consequence of the drift parameter.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

V_COLUMNS = [f"V{i}" for i in range(1, 29)]
FEATURES = [*V_COLUMNS, "Amount"]
COLUMNS = ["Time", *V_COLUMNS, "Amount", "Class"]

ULB_ROWS = 284_807
ULB_FRAUDS = 492
TWO_DAYS_SECONDS = 172_792

# Tactic shifts, in units of each component's standard deviation.
TACTIC_A = {"V14": -4.0, "V12": -3.5, "V10": -3.0, "V4": 2.5, "V11": 2.5, "V3": -2.0}
TACTIC_B = {"V17": -4.0, "V16": -3.0, "V7": -3.0, "V2": 2.5, "V9": -2.5, "V18": -2.0}


def _hour_weights() -> np.ndarray:
    hours = np.arange(48)
    # Quietest around 04:00, busiest around 16:00, like card traffic.
    return 0.2 + 0.8 * (1 - np.cos(2 * np.pi * ((hours % 24) - 4) / 24)) / 2


def make_ulb_standin(
    n_rows: int = ULB_ROWS,
    n_fraud: int = ULB_FRAUDS,
    seed: int = 42,
    drift: float = 0.8,
    strength_max: float = 1.5,
    card_testing_share: float = 0.4,
) -> pd.DataFrame:
    """Generate the synthetic stand-in with the ULB shape (columns and class prior)."""
    if not 0 < n_fraud < n_rows:
        raise ValueError("need 0 < n_fraud < n_rows")
    rng = np.random.default_rng(seed)

    w = _hour_weights()
    hour = rng.choice(48, size=n_rows, p=w / w.sum())
    time = np.minimum(hour * 3600 + rng.integers(0, 3600, size=n_rows), TWO_DAYS_SECONDS)
    time = np.sort(time).astype(float)

    std = 2.0 * 0.92 ** np.arange(28)
    df_t = 6.0
    v = rng.standard_t(df_t, size=(n_rows, 28)) / np.sqrt(df_t / (df_t - 2)) * std

    amount = np.exp(rng.normal(3.0, 1.3, size=n_rows))

    y = np.zeros(n_rows, dtype=int)
    fraud_rows = np.sort(rng.choice(n_rows, size=n_fraud, replace=False))
    y[fraud_rows] = 1

    frac_time = time[fraud_rows] / TWO_DAYS_SECONDS
    p_b = (1 - drift) / 2 + drift * frac_time
    use_b = rng.random(n_fraud) < p_b
    strength = rng.uniform(0.0, strength_max, size=n_fraud)
    col = {c: i for i, c in enumerate(V_COLUMNS)}
    shift = np.zeros((n_fraud, 28))
    for tactic, mask in ((TACTIC_A, ~use_b), (TACTIC_B, use_b)):
        for name, s in tactic.items():
            j = col[name]
            shift[mask, j] = s * std[j]
    v[fraud_rows] = v[fraud_rows] * 1.5 + shift * strength[:, None]

    tiny = rng.random(n_fraud) < card_testing_share
    amount[fraud_rows] = np.where(
        tiny, rng.uniform(0.5, 2.0, size=n_fraud), np.exp(rng.normal(4.0, 1.6, size=n_fraud))
    )

    frame = pd.DataFrame(v, columns=V_COLUMNS)
    frame.insert(0, "Time", time)
    frame["Amount"] = np.round(amount, 2)
    frame["Class"] = y
    return frame[COLUMNS]


def load_ulb(path: str | Path) -> pd.DataFrame:
    """Load the real ULB CSV; fails with a clear message when it is absent."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"{p} not found. ULB needs a free Kaggle login and is never redistributed: "
            "download it by hand, then run `python scripts/download_data.py verify ulb`."
        )
    frame = pd.read_csv(p)
    missing = [c for c in COLUMNS if c not in frame.columns]
    if missing:
        raise ValueError(f"{p} is missing columns {missing}")
    return frame[COLUMNS].reset_index(drop=True)


def frame_hash(frame: pd.DataFrame) -> str:
    """sha256 over the column names and pandas' per-row hashes (index included)."""
    h = hashlib.sha256(",".join(map(str, frame.columns)).encode())
    h.update(pd.util.hash_pandas_object(frame, index=True).to_numpy().tobytes())
    return h.hexdigest()
