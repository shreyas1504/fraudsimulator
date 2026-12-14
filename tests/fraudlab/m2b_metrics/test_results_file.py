"""The committed results file (Docker run, seed 42) is complete and consistent with the
pre-registration; misses, if any, are reported rather than hidden."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from contracts.results import validate_envelope
from pipeline.bench import METRIC_KEYS, TIMING_METRICS, load_config

PATH = Path("results/lab/m2b_pipeline.json")


@pytest.fixture(scope="module")
def results():
    return json.loads(PATH.read_text())


def test_results_file_has_every_metric_and_provenance(results):
    validate_envelope(results)
    assert set(METRIC_KEYS) <= set(results["metrics"])
    assert results["provenance"]["seed"] == 42
    assert results["metrics"]["environment"]["value"]["backend"] == "docker"
    assert results["metrics"]["events"]["value"] == 200_000
    for name in TIMING_METRICS:
        assert results["metrics"][name]["volatile"] is True


def test_results_backfill_hash_match_is_true(results):
    assert results["metrics"]["backfill_hash_match"]["value"] is True


def test_results_report_misses_consistently(results):
    m, t = results["metrics"], load_config()["thresholds"]
    misses = set(m["throughput_latency_misses"]["value"])
    assert ("throughput" in misses) == (
        m["throughput_events_per_second"]["value"] < t["throughput_eps"]
    )
    assert ("latency_p50" in misses) == (m["latency_p50_ms"]["value"] > t["latency_p50_ms"])
    assert ("latency_p99" in misses) == (m["latency_p99_ms"]["value"] > t["latency_p99_ms"])
    assert m["latency_thresholds_met"]["value"] == (not misses & {"latency_p50", "latency_p99"})
    assert m["throughput_thresholds_met"]["value"] == ("throughput" not in misses)
    assert m["correctness_misses"]["value"] == []
