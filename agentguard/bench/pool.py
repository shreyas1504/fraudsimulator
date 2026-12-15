"""The one way product experiments start worker processes.

Workers are started with ``spawn`` on every platform. Linux defaults to ``fork``, and a child forked
from a process that has already run XGBoost (OpenMP threads) deadlocks and never returns. ``spawn``
is also what macOS uses by default, so pinning it changes no result.
"""

from __future__ import annotations

import multiprocessing
from concurrent.futures import ProcessPoolExecutor


def process_pool(workers: int | None) -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"))
