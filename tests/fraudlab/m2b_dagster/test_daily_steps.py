"""The day functions on synthetic gold inputs: the logistic path, rank policy and queue."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pipeline import daily


def _inputs(lake, day, n=400, seed=0):
    rng = np.random.default_rng(seed)
    end = daily.day_end_ts(day)
    fraud = rng.random(n) < 0.1
    ts = end - rng.uniform(2 * 3600, 5 * 86400, n)  # labels (+1 h) all known by day end
    df = pd.DataFrame(
        {
            "event_id": [f"e{i:04d}" for i in range(n)],
            "event_ts": ts,
            "event_date": pd.to_datetime(ts, unit="s").date,
            "card_id": "c",
            "source": "card",
            "merchant_category": "5411",
            "channel": np.where(fraud, "ecom", "pos"),
            "amount_cents": np.where(fraud, 90_000, 4_000) + rng.integers(0, 500, n),
            "card_tx_count_1h": np.where(fraud, 6, 1),
            "card_tx_count_24h": np.where(fraud, 9, 2),
            "card_distinct_devices_24h": np.where(fraud, 3, 1),
            "amount_vs_card_median_30d": np.where(fraud, 8.0, 1.0),
            "is_fraud": fraud,
            "label_available_ts": np.where(fraud, ts + 3600, ts + 120 * 86400),
        }
    )
    gold = lake / "runs" / day / "gold"
    gold.mkdir(parents=True)
    df.to_parquet(gold / "model_inputs.parquet", index=False)
    return df


def test_logistic_model_scores_fraud_higher_and_the_policy_ranks_by_score(tmp_path):
    day = "2026-01-05"
    df = _inputs(tmp_path, day)
    model = daily.train_day(tmp_path, day)
    assert model["kind"] == "logistic" and model["n_known_fraud"] == int(df["is_fraud"].sum())
    daily.score_day(tmp_path, day)
    s = pd.read_parquet(tmp_path / "ml" / day / "scores.parquet")
    assert s.loc[s["is_fraud"], "score"].min() > s.loc[~s["is_fraud"], "score"].max()

    out = daily.decide_day(tmp_path, day, decline_rate=0.01, review_rate=0.05)
    n_today = len(s)
    assert out["decline"] == int(0.01 * n_today) and out["step_up"] == int(0.05 * n_today)
    d = pd.read_parquet(tmp_path / "ml" / day / "decisions.parquet")
    top = d.sort_values("rank").head(out["decline"] + out["step_up"])
    assert set(top["action"]) <= {"decline", "step_up"}

    q = daily.queue_day(tmp_path, day, capacity=2)
    assert q["reviewed"] == min(2, out["step_up"])
    assert q["unreviewed_released"] == out["step_up"] - q["reviewed"]
    saved = json.loads((tmp_path / "ml" / day / "queue.json").read_text())
    assert (
        saved["fraud_missed"] + saved["fraud_declined"] + saved["fraud_caught_in_review"]
        == (saved["fraud"])
    )


def test_training_is_deterministic(tmp_path):
    day = "2026-01-05"
    _inputs(tmp_path, day, seed=3)
    assert daily.train_day(tmp_path, day) == daily.train_day(tmp_path, day)


def test_no_known_fraud_gives_the_smoothed_base_rate(tmp_path):
    day = "2026-01-05"
    df = _inputs(tmp_path, day)
    df["label_available_ts"] = df["event_ts"] + 10 * 86400  # nothing known yet
    df.to_parquet(tmp_path / "runs" / day / "gold" / "model_inputs.parquet", index=False)
    model = daily.train_day(tmp_path, day)
    assert model["kind"] == "base_rate" and model["score"] == 1 / (len(df) + 2)


def test_in_memory_broker_log_start_offset():
    import pytest

    from streaming.broker import InMemoryBroker

    b = InMemoryBroker(offset_base=1000)
    b.create_topic("t", 1)
    p = b.producer()
    for i in range(3):
        p.send("t", b"k", str(i).encode())
    c = b.consumer("g", ["t"])
    recs = c.poll_batch(10)
    assert [r.offset for r in recs] == [1000, 1001, 1002]
    assert b.end_offsets("t") == {0: 1003}
    c.commit({("t", 0): 1002})
    assert [r.value for r in b.consumer("g", ["t"]).poll_batch(10)] == [b"2"]
    with pytest.raises(ValueError):
        InMemoryBroker(offset_base=-1)
