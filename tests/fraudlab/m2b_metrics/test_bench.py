"""Acceptance 1-3 on a small in-memory run: every metric, correctness, backfill hash, determinism."""

from __future__ import annotations

from pipeline.bench import METRIC_KEYS, TIMING_METRICS

from contracts.results import results_hash, validate_envelope


def test_every_metric_is_reported_with_provenance(small_run):
    validate_envelope(small_run)
    assert set(METRIC_KEYS) <= set(small_run["metrics"])
    prov = small_run["provenance"]
    assert prov["seed"] == 42 and prov["config_hash"] and prov["data_hash"]
    assert small_run["preregistration"] == "docs/preregistration/m2b-metrics.md"
    env = small_run["metrics"]["environment"]["value"]
    assert env["backend"] == "memory" and {"kafka_image", "redis_image", "machine"} <= set(env)
    for name in TIMING_METRICS:
        assert small_run["metrics"][name].get("volatile") is True, name


def test_backfill_hash_matches(small_run):
    assert small_run["metrics"]["backfill_hash_match"]["value"] is True


def test_faults_are_injected_at_the_preregistered_rates(small_run):
    m = small_run["metrics"]
    n = m["events"]["value"]
    assert n == 6000
    assert 0.03 < m["duplicates_injected"]["value"] / n < 0.07
    assert 0.01 < m["late_injected"]["value"] / n < 0.03
    assert m["malformed_injected"]["value"] > 0


def test_correctness_items_hold(small_run):
    m = small_run["metrics"]
    for name in (
        "duplicates_removed",
        "duplicates_removed_online",
        "late_events_recovered",
        "late_events_recovered_online",
        "malformed_quarantined",
    ):
        assert m[name]["value"] == 1.0, name
    assert m["valid_records_quarantined"]["value"] == 0
    assert m["correctness_misses"]["value"] == []
    assert all(m["preregistered_correctness_met"]["value"].values())


def test_misses_are_reported_against_the_preregistered_bars(small_run, small_cfg):
    m = small_run["metrics"]
    t = small_cfg["thresholds"]
    misses = set(m["throughput_latency_misses"]["value"])
    assert ("throughput" in misses) == (
        m["throughput_events_per_second"]["value"] < t["throughput_eps"]
    )
    assert ("latency_p50" in misses) == (m["latency_p50_ms"]["value"] > t["latency_p50_ms"])
    assert ("latency_p99" in misses) == (m["latency_p99_ms"]["value"] > t["latency_p99_ms"])


def test_two_runs_with_the_same_seed_have_the_same_results_hash(small_run, small_cfg, tmp_path):
    from pipeline.bench import run_bench

    again = run_bench(small_cfg, seed=42, backend="memory", workdir=tmp_path)
    assert results_hash(again) == results_hash(small_run)


def test_thresholds_are_the_preregistered_ones(small_cfg):
    import re
    from pathlib import Path

    text = Path("docs/preregistration/m2b-metrics.md").read_text()
    t = small_cfg["thresholds"]
    assert f">= {t['throughput_eps']:,}" in text
    assert (
        f"p50 <= {t['latency_p50_ms']} ms" in text and f"p99 <= {t['latency_p99_ms']:,} ms" in text
    )
    assert re.search(r"fixed stream of 200,000 events", text) and small_cfg["n_events"] == 6000
    from pipeline.bench import load_config

    full = load_config()
    assert full["n_events"] == 200_000
    assert full["faults"]["duplicate_rate"] == 0.05 and full["faults"]["late_rate"] == 0.02
    assert full["warmup_seconds"] == 10 and full["window_seconds"] == 60
