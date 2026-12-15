"""Launch 2: the pipeline launch passes scripts/launch_gate.py and its notes state every miss."""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
GATE = "scripts/launch_gate.py"
PIPELINE = ROOT / "results" / "lab" / "m2b_pipeline.json"


def clean_env(home: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
        "HOME": str(home),
        "LANG": "C.UTF-8",
    }


def run_gate(repo: Path, *args: str, home: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, GATE, "--launch", "2", *args],
        cwd=repo,
        env=clean_env(home),
        capture_output=True,
        text=True,
        timeout=600,
    )


def home_for(tmp_path: Path) -> Path:
    h = tmp_path / "home"
    h.mkdir(exist_ok=True)
    return h


def load_gate():
    spec = importlib.util.spec_from_file_location("launch_gate", ROOT / GATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def clone(tmp_path_factory) -> Path:
    dest = tmp_path_factory.mktemp("fresh") / "clone"
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(dest)], check=True)
    subprocess.run(["git", "checkout", "-q", "--detach", sha], cwd=dest, check=True)
    return dest


@pytest.fixture
def scratch(clone, tmp_path) -> Path:
    dest = tmp_path / "copy"
    shutil.copytree(clone, dest)
    return dest


# --------------------------------------------------------------------- the happy path


def test_launch2_gate_passes_on_a_fresh_clone_with_an_empty_environment(clone, tmp_path):
    out = tmp_path / "report.json"
    run = run_gate(clone, "--json", str(out), home=home_for(tmp_path))
    assert run.returncode == 0, run.stdout + run.stderr
    report = json.loads(out.read_text())
    assert report["launch"] == 2 and report["go"] is True
    assert all(c["ok"] for c in report["checks"])


# --------------------------------------------------------------------- misses are found and must be stated


def test_a_false_boolean_met_metric_counts_as_a_missed_threshold(tmp_path):
    gate = load_gate()
    (tmp_path / "docs" / "preregistration").mkdir(parents=True)
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "r.json").write_text(
        json.dumps(
            {
                "metrics": {
                    "speed_thresholds_met": {"value": False},
                    "other_thresholds_met": {"value": True},
                    "preregistered_correctness_met": {"value": {"a": True, "b": False}},
                    "not_a_threshold": {"value": False},
                }
            }
        )
    )
    (tmp_path / "docs" / "preregistration" / "p.md").write_text(
        "## Result\nSee `results/r.json`.\nOverall: missed\n"
    )
    gate.prereg_ids = lambda root, launch: ["p"]
    assert sorted(gate.missed(tmp_path, 2)) == ["r: b", "r: speed_thresholds_met"]


def test_the_pipeline_misses_are_detected_from_the_results_file():
    gate = load_gate()
    found = set(gate.missed(ROOT, 2))
    metrics = json.loads(PIPELINE.read_text())["metrics"]
    for key in ("throughput_thresholds_met", "latency_thresholds_met"):
        if metrics[key]["value"] is False:
            assert f"m2b_pipeline: {key}" in found


def test_release_notes_that_hide_the_throughput_miss_are_a_no_go(scratch, tmp_path):
    f = scratch / "docs" / "launch" / "launch2.md"
    f.write_text(f.read_text().replace("`m2b_pipeline: throughput_thresholds_met`", "(removed)"))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1
    assert "throughput_thresholds_met" in run.stdout


def test_a_missing_launch2_decision_record_is_a_no_go(scratch, tmp_path):
    next((scratch / "docs" / "decisions").glob("ADR-017-*.md")).unlink()
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "ADR-017" in run.stdout


def test_a_pending_m2b_metrics_result_is_a_no_go(scratch, tmp_path):
    p = scratch / "docs" / "preregistration" / "m2b-metrics.md"
    p.write_text(re.sub(r"(## Result\n).*\Z", r"\1pending\n", p.read_text(), flags=re.S))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "m2b-metrics" in run.stdout


# --------------------------------------------------------------------- the content it guards


def test_m2b_metrics_result_links_its_results_and_states_a_verdict():
    text = (ROOT / "docs" / "preregistration" / "m2b-metrics.md").read_text()
    result = text.split("## Result", 1)[1]
    assert "pending" not in result.lower()
    assert "results/lab/m2b_pipeline.json" in result
    assert re.search(r"Overall:\s*(met|partly met|missed)", result)


def test_release_notes_numbers_come_from_the_results_file():
    notes = (ROOT / "docs" / "launch" / "launch2.md").read_text()
    m = json.loads(PIPELINE.read_text())["metrics"]
    for key in ("throughput_events_per_second", "latency_p50_ms", "latency_p99_ms"):
        assert f"{m[key]['value']:,}" in notes or str(m[key]["value"]) in notes, key
    assert "results/lab/m2b_pipeline.json" in notes
    assert "results/lab/m2_parity.json" in notes


def test_the_pipeline_runbook_covers_every_check_and_crash_recovery():
    text = (ROOT / "docs" / "runbooks" / "dagster-checks.md").read_text()
    for check in ("null_rate", "amount_range", "label_delay", "freshness", "row_count_anomaly"):
        assert f"## {check}" in text, check
    assert "## Crash during ingest" in text
    notes = (ROOT / "docs" / "launch" / "launch2.md").read_text()
    assert "runbooks/dagster-checks.md" in notes


def test_release_notes_and_changelog_exist():
    notes = (ROOT / "docs" / "launch" / "launch2.md").read_text()
    for heading in ("## What shipped", "## What did not work", "## How to reproduce"):
        assert heading in notes, heading
    assert "## [2.0.0]" in (ROOT / "CHANGELOG.md").read_text()
