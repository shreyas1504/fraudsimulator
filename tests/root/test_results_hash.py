"""results_hash: wall-clock timing metrics flagged volatile are excluded; nothing else is."""

from __future__ import annotations

import copy

import pytest

from contracts.results import build_envelope, results_hash, validate_envelope


def env(p99=0.55, catch=0.9, volatile=True, name="p99_latency_ms", ci=(0.5, 0.6)):
    timing = {"value": p99, "ci_low": ci[0], "ci_high": ci[1], "unit": "ms"}
    if volatile:
        timing["volatile"] = True
    return build_envelope(
        task="t",
        experiment="e",
        seed=1,
        config={},
        data_paths=[],
        metrics={name: timing, "catch_rate": {"value": catch}},
        preregistration=None,
        limitations=["x"],
        runtime_seconds=0.1,
    )


def test_volatile_envelope_still_validates():
    validate_envelope(env())


def test_changing_a_volatile_timing_value_or_ci_keeps_the_hash():
    assert results_hash(env(p99=0.55)) == results_hash(env(p99=0.91, ci=(0.1, 7.0)))


def test_changing_a_non_volatile_metric_changes_the_hash():
    assert results_hash(env(catch=0.9)) != results_hash(env(catch=0.91))


def test_the_same_timing_metric_without_the_flag_is_hashed():
    assert results_hash(env(p99=0.55, volatile=False)) != results_hash(
        env(p99=0.91, volatile=False)
    )


def test_removing_the_volatile_flag_changes_the_hash():
    assert results_hash(env(volatile=True)) != results_hash(env(volatile=False))


@pytest.mark.parametrize("name", ["catch_rate_x", "accuracy", "false_block_rate", "n_decisions"])
def test_the_flag_on_a_non_timing_metric_is_ignored_so_nondeterminism_is_still_caught(name):
    a, b = env(p99=0.1, name=name), env(p99=0.2, name=name)
    assert results_hash(a) != results_hash(b)


@pytest.mark.parametrize(
    "name", ["p99_latency_ms", "decision_latency", "total_seconds", "throughput_eps"]
)
def test_timing_names_are_honoured(name):
    assert results_hash(env(p99=0.1, name=name)) == results_hash(env(p99=0.2, name=name))


def test_hash_does_not_mutate_the_envelope():
    e = env()
    before = copy.deepcopy(e)
    results_hash(e)
    assert e == before
