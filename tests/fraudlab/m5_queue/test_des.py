"""Acceptance 1 and 2: M/M/c wait matches Erlang-C; deadline accounting; ordering per policy."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fraudlab.queue.des import (
    BACKLOG,
    EXPIRED,
    IN_TIME,
    LATE,
    erlang_c_wait,
    mmc_check,
    simulate,
)
from fraudlab.queue.policies import POLICIES, priority_keys


def test_erlang_c_hand_values():
    # M/M/1: Wq = rho / (mu - lambda); lambda=3, mu=4 -> 0.75 h
    assert erlang_c_wait(3.0, 4.0, 1) == pytest.approx(0.75)
    # M/M/2, lambda=2, mu=1.5: a=4/3, rho=2/3, C=0.5333..., Wq = C / (2*1.5 - 2) = 0.5333
    assert erlang_c_wait(2.0, 1.5, 2) == pytest.approx(0.533333, rel=1e-4)
    with pytest.raises(ValueError):
        erlang_c_wait(5.0, 1.0, 4)  # unstable


@pytest.mark.parametrize("rho", [0.5, 0.8])
def test_mmc_simulated_mean_wait_matches_erlang_c_within_5_percent(rho):
    # Engine check: two analysts (most alerts wait, so the mean wait is not dominated by rare
    # events) and 1M arrivals; across 15 seeds the error had sd 0.8% (rho 0.5) and 1.7% (0.8).
    # The pre-registered 10-analyst, 100,000-arrival check is run and reported by the experiment.
    out = mmc_check(rho=rho, mu=4.0, c=2, n_arrivals=1_000_000, warmup=10_000, seed=7)
    assert out["rel_error"] <= 0.05, out


def test_policy_orders_alerts_that_wait_together():
    # one analyst busy until t=1 with alert 0; alerts 1..3 arrive while it is busy
    arrival = np.array([0.0, 0.1, 0.2, 0.3])
    service = np.array([1.0, 1.0, 1.0, 1.0])
    p = np.array([0.5, 0.2, 0.9, 0.5])
    amount = np.array([10.0, 1000.0, 10.0, 100.0])
    deadline = np.full(4, np.inf)
    orders = {}
    for name in POLICIES:
        res = simulate(arrival, service, deadline, priority_keys(name, arrival, p, amount), c=1)
        orders[name] = list(np.argsort(res.start))
    assert orders["fifo"] == [0, 1, 2, 3]
    assert orders["probability"] == [0, 2, 3, 1]  # 0.9, 0.5, 0.2
    assert orders["expected_loss"] == [0, 1, 3, 2]  # 200, 50, 9
    with pytest.raises(KeyError):
        priority_keys("lifo", arrival, p, amount)


def test_expired_alerts_are_skipped_and_late_ones_are_not_caught():
    arrival = np.array([0.0, 0.0, 0.0])
    service = np.array([2.0, 2.0, 2.0])
    deadline = arrival + np.array([10.0, 3.0, 1.5])
    res = simulate(arrival, service, deadline, arrival + np.arange(3) * 1e-9, c=1)
    # alert 0 runs 0-2 (in time); alert 1 starts at 2, ends 4 > 3 (late); alert 2 expired at 1.5
    assert list(res.status) == [IN_TIME, LATE, EXPIRED]
    assert np.isnan(res.start[2])


def test_backlog_and_expiry_at_the_end_of_the_horizon():
    arrival = np.array([0.0, 0.5, 0.6])
    service = np.array([5.0, 1.0, 1.0])
    deadline = arrival + np.array([24.0, 24.0, 2.0])
    res = simulate(arrival, service, deadline, arrival, c=1, t_end=4.0)
    assert list(res.status) == [IN_TIME, BACKLOG, EXPIRED]


@settings(max_examples=150, deadline=None)
@given(
    n=st.integers(1, 40),
    c=st.integers(1, 4),
    seed=st.integers(0, 10_000),
    policy=st.sampled_from(POLICIES),
)
def test_deadline_accounting_property(n, c, seed, policy):
    rng = np.random.default_rng(seed)
    arrival = np.sort(rng.uniform(0, 10, n))
    service = rng.exponential(1.0, n)
    deadline = arrival + rng.uniform(0.5, 4.0, n)
    keys = priority_keys(policy, arrival, rng.random(n), rng.lognormal(3, 1, n))
    res = simulate(arrival, service, deadline, keys, c=c, t_end=12.0)
    in_time = res.status == IN_TIME
    assert np.all(res.done[in_time] <= deadline[in_time] + 1e-12)  # caught => done by deadline
    late = res.status == LATE
    assert np.all(res.done[late] > deadline[late])
    started = ~np.isnan(res.start)
    assert np.all(res.start[started] >= arrival[started] - 1e-12)
    assert np.all(res.start[started] < deadline[started])  # nobody starts an expired alert
    # never more than c reviews at once
    events = sorted(
        [(t, 1) for t in res.start[started]] + [(t, -1) for t in res.done[started]],
        key=lambda e: (e[0], e[1]),
    )
    busy = np.cumsum([e[1] for e in events]) if events else np.array([0])
    assert busy.max() <= c
