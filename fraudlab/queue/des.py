"""Discrete-event simulation of an analyst review queue, built on ``heapq``.

``c`` identical analysts take alerts from a priority queue (lowest key first; ties by arrival
index). Reviews are non-preemptive. An alert whose deadline has passed when an analyst would pick
it is discarded as expired (no one reviews an alert that can no longer be acted on in time). An
alert whose review starts before its deadline but finishes after it is ``LATE``: reviewed, but
never counted as caught. No review starts at or after ``t_end``; alerts still waiting then are
``EXPIRED`` if their deadline has passed by ``t_end`` and ``BACKLOG`` otherwise.

Times are in hours. ``mmc_check`` validates the engine against the Erlang-C mean wait of an
M/M/c queue (pre-registration m5-queue, criterion 1).
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

import numpy as np

IN_TIME, LATE, EXPIRED, BACKLOG = 0, 1, 2, 3
STATUS_NAMES = ("in_time", "late", "expired", "backlog")


@dataclass
class QueueResult:
    start: np.ndarray  # nan when never started
    done: np.ndarray
    status: np.ndarray


def simulate(
    arrival: np.ndarray,
    service: np.ndarray,
    deadline: np.ndarray,
    keys: np.ndarray,
    c: int,
    t_end: float = math.inf,
) -> QueueResult:
    """Run the queue. ``arrival`` must be sorted; ``keys`` set the service order (low first)."""
    arrival = np.asarray(arrival, float)
    if len(arrival) > 1 and np.any(np.diff(arrival) < 0):
        raise ValueError("arrivals must be sorted")
    if c < 1:
        raise ValueError("need at least one analyst")
    n = len(arrival)
    arr = arrival.tolist()
    svc = np.asarray(service, float).tolist()
    dl = np.asarray(deadline, float).tolist()
    key = np.asarray(keys, float).tolist()
    start = np.full(n, np.nan)
    done = np.full(n, np.nan)
    status = np.full(n, BACKLOG, dtype=np.int8)

    free = [0.0] * c  # min-heap of the times analysts become free
    queue: list[tuple[float, int]] = []
    i = 0
    while True:
        t = free[0]
        if t >= t_end:
            break
        while i < n and arr[i] <= t:
            heapq.heappush(queue, (key[i], i))
            i += 1
        if not queue:
            if i >= n:
                break
            heapq.heapreplace(free, arr[i])  # idle until the next arrival
            continue
        _, j = heapq.heappop(queue)
        if t >= dl[j]:
            status[j] = EXPIRED
            continue
        end = t + svc[j]
        start[j], done[j] = t, end
        status[j] = IN_TIME if end <= dl[j] else LATE
        heapq.heapreplace(free, end)

    waiting = [j for _, j in queue] + [j for j in range(i, n) if arr[j] < t_end]
    for j in waiting:
        status[j] = EXPIRED if dl[j] <= t_end else BACKLOG
    return QueueResult(start, done, status)


def erlang_c_wait(lam: float, mu: float, c: int) -> float:
    """Mean waiting time in queue (hours) of an M/M/c queue (Erlang C)."""
    a = lam / mu
    rho = a / c
    if rho >= 1:
        raise ValueError("unstable queue: utilisation must be below 1")
    term, total = 1.0, 1.0  # a^k / k!, summed for k < c
    for k in range(1, c):
        term *= a / k
        total += term
    last = term * a / c / (1 - rho)  # a^c / c! / (1 - rho)
    prob_wait = last / (total + last)
    return prob_wait / (c * mu - lam)


def mmc_check(
    rho: float, mu: float, c: int, n_arrivals: int, warmup: int, seed: int
) -> dict[str, float]:
    """Simulated mean wait of an M/M/c queue in random order vs Erlang C.

    ``warmup`` extra arrivals are simulated first and excluded, so the queue does not start empty
    in the measured window. Random order (uniform keys) has the same mean wait as FIFO.
    """
    lam = rho * c * mu
    rng = np.random.default_rng(seed)
    n = n_arrivals + warmup
    arrival = np.cumsum(rng.exponential(1.0 / lam, n))
    service = rng.exponential(1.0 / mu, n)
    res = simulate(arrival, service, np.full(n, np.inf), rng.random(n), c)
    wait = (res.start - arrival)[warmup:]
    sim = float(np.mean(wait))
    theory = erlang_c_wait(lam, mu, c)
    return {
        "rho": rho,
        "lambda": lam,
        "mu": mu,
        "c": c,
        "n_arrivals": n_arrivals,
        "warmup": warmup,
        "simulated_wait_hours": sim,
        "erlang_c_wait_hours": theory,
        "rel_error": abs(sim - theory) / theory,
    }
