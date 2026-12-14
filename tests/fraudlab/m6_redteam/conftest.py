"""Fixtures for the m6 tests (helpers live in _toy.py: importlib mode cannot import conftest)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("m6_toy", Path(__file__).with_name("_toy.py"))
toy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(toy)

import pytest  # noqa: E402

from fraudlab.redteam.constraints import Constraints, FeatureLayout  # noqa: E402


@pytest.fixture(scope="session")
def layout():
    return FeatureLayout.from_names(toy.NAMES)


@pytest.fixture(scope="session")
def cons():
    return Constraints(amount_rel=0.2, max_hour_shift=6.0, max_parts=3, neighbours=toy.NEIGHBOURS)
