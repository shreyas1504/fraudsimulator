"""Dagster code location: ``dagster dev -m pipeline.definitions`` (partitions = the simulated period)."""

from __future__ import annotations

import dagster as dg

from pipeline.orchestration import LabResource, build_assets, simulator_period

_start, _end = simulator_period()
defs = dg.Definitions(assets=build_assets(_start, _end), resources={"lab": LabResource()})
