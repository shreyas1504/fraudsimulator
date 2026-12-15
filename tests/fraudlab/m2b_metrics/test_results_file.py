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


def test_determinism_hash_ignores_every_wall_clock_dependent_number(results):
    """Gate attempt 2 failed determinism: the latency metrics carried n = samples inside the 60 s
    wall-clock window, which varies between runs. Every timing-dependent count must live in a
    volatile timing metric so the results hash covers only what the seed fixes."""
    import copy

    from contracts.results import results_hash

    m = results["metrics"]
    assert "n" not in m["latency_p50_ms"] and "n" not in m["latency_p99_ms"]
    assert m["latency_window_samples"]["volatile"] is True
    assert "latency_window_samples" in TIMING_METRICS
    other = copy.deepcopy(results)
    for name in TIMING_METRICS:
        other["metrics"][name]["value"] = 1.0  # a different machine, a different run
    assert results_hash(other) == results_hash(results)
