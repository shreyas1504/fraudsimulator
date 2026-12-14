"""The leaky pipeline: the repository's original scoring code, kept on purpose.

``score_transactions`` below is a verbatim copy of ``legacy/fraud_engine.py`` (only the
imports are grouped). Its default mode copies the label into the prediction
(``predicted_fraud == Class``); its ML mode fits the scaler on every row, splits at random and
then scores every row, including the ones the model was trained on. Do not fix it here: it is
the "before" of the M1 story, and ``run_leaky`` measures it.
"""

from __future__ import annotations

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

from fraudlab.eval._common import PipelineResult


def score_transactions(df, use_ml=False, threshold=0.5):
    if not use_ml:
        df['predicted_fraud'] = df['Class']  # fmt: skip
        df['fraud_status'] = df['Class'].apply(lambda x: '🔴 FRAUD' if x == 1 else '🟢 LEGIT')  # fmt: skip
        return df, None

    X = df.drop(columns=['Class', 'Time'])  # fmt: skip
    y = df['Class']  # fmt: skip

    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.3, random_state=42, stratify=y)  # fmt: skip  # noqa: RUF059 (verbatim legacy)

    model = LogisticRegression(max_iter=1000, class_weight="balanced")
    model.fit(X_train, y_train)

    y_proba = model.predict_proba(X_scaled)[:, 1]
    y_pred = (y_proba >= threshold).astype(int)

    df['predicted_fraud'] = y_pred  # fmt: skip
    df['fraud_status'] = df['predicted_fraud'].apply(lambda x: '🔴 FRAUD' if x == 1 else '🟢 LEGIT')  # fmt: skip

    cm = confusion_matrix(y, y_pred)
    return df, cm


def has_label_copy(scored: pd.DataFrame) -> bool:
    """True when the 'prediction' is the label itself (the legacy bug)."""
    return bool((scored["predicted_fraud"] == scored["Class"]).all())


def run_leaky(frame: pd.DataFrame, seed: int = 42, **kwargs) -> PipelineResult:
    """The leaky pipeline with all five flaws (label copy, scored on all rows, scaler fit on all
    rows, threshold picked on test, random split)."""
    from fraudlab.eval.ablation import LEAKY_SPEC, run_spec

    return run_spec(frame, LEAKY_SPEC, seed, **kwargs)
