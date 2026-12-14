"""scripts/launch_gate.py: the go/no-go for a launch, run on a fresh clone with an empty environment."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
GATE = "scripts/launch_gate.py"


def clean_env(home: Path) -> dict[str, str]:
    """No keys, no tokens: only what a fresh shell has."""
    return {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
        "HOME": str(home),
        "LANG": "C.UTF-8",
    }


def run_gate(repo: Path, *args: str, home: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, GATE, "--launch", "1", *args],
        cwd=repo,
        env=clean_env(home),
        capture_output=True,
        text=True,
        timeout=600,
    )


@pytest.fixture(scope="module")
def clone(tmp_path_factory) -> Path:
    base = tmp_path_factory.mktemp("fresh")
    dest = base / "clone"
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(ROOT), str(dest)], check=True)
    subprocess.run(["git", "checkout", "-q", "--detach", sha], cwd=dest, check=True)
    return dest


@pytest.fixture
def scratch(clone, tmp_path) -> Path:
    """A throwaway copy of the fresh clone that a test may damage."""
    dest = tmp_path / "copy"
    shutil.copytree(clone, dest)
    return dest


def home_for(tmp_path: Path) -> Path:
    h = tmp_path / "home"
    h.mkdir(exist_ok=True)
    return h


# --------------------------------------------------------------------- the happy path


def test_gate_passes_on_a_fresh_clone_with_an_empty_environment(clone, tmp_path):
    run = run_gate(clone, home=home_for(tmp_path))
    assert run.returncode == 0, run.stdout + run.stderr
    assert "GO" in run.stdout
    assert "FAIL" not in run.stdout


def test_gate_writes_a_json_report_listing_every_check(clone, tmp_path):
    out = tmp_path / "report.json"
    run = run_gate(clone, "--json", str(out), home=home_for(tmp_path))
    assert run.returncode == 0, run.stdout + run.stderr
    report = json.loads(out.read_text())
    assert report["launch"] == 1 and report["go"] is True
    names = {c["name"] for c in report["checks"]}
    assert {
        "tasks-done",
        "board-current",
        "doctor",
        "readme-numbers",
        "results-valid",
        "preregistrations",
        "adrs",
        "release-notes",
    } <= names
    assert all(c["ok"] for c in report["checks"])


# --------------------------------------------------------------------- it must be able to say no


def test_an_unfinished_task_is_a_no_go(scratch, tmp_path):
    f = scratch / ".agents" / "status" / "x3-eval.json"
    d = json.loads(f.read_text())
    d["status"] = "claimed"
    f.write_text(json.dumps(d))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "NO-GO" in run.stdout
    assert "x3-eval" in run.stdout


def test_a_missing_gate_record_is_a_no_go(scratch, tmp_path):
    (scratch / "results" / "gates" / "x2-firewall.json").unlink()
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "x2-firewall" in run.stdout


def test_a_pending_preregistration_result_is_a_no_go(scratch, tmp_path):
    p = scratch / "docs" / "preregistration" / "x3-eval.md"
    text = p.read_text()
    p.write_text(re.sub(r"(## Result\n).*\Z", r"\1pending\n", text, flags=re.S))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1
    assert "x3-eval" in run.stdout and "Result" in run.stdout


def test_a_result_without_an_overall_verdict_is_a_no_go(scratch, tmp_path):
    p = scratch / "docs" / "preregistration" / "x2-firewall.md"
    p.write_text(re.sub(r"Overall:[^\n]*", "", p.read_text()))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "Overall" in run.stdout


def test_a_stale_readme_table_is_a_no_go(scratch, tmp_path):
    f = scratch / "README.md"
    f.write_text(f.read_text().replace("0.8583", "0.9999"))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "readme-numbers" in run.stdout


def test_a_corrupt_results_file_is_a_no_go(scratch, tmp_path):
    (scratch / "results" / "agentguard" / "x3_eval.json").write_text("{not json")
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "results-valid" in run.stdout


def test_release_notes_that_hide_a_missed_threshold_are_a_no_go(scratch, tmp_path):
    f = scratch / "docs" / "launch" / "launch1.md"
    f.write_text(f.read_text().replace("`x3_eval: north_star`", "(removed)"))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1
    assert "north_star" in run.stdout


def test_a_missing_changelog_entry_is_a_no_go(scratch, tmp_path):
    f = scratch / "CHANGELOG.md"
    f.write_text("# Changelog\n")
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "CHANGELOG" in run.stdout


# --------------------------------------------------------------------- the content it guards


def test_every_launch1_preregistration_links_its_results_and_states_a_verdict():
    for name in ("m1-leaky-vs-honest", "x2-firewall", "x2b-intent-v2", "x3-eval"):
        text = (ROOT / "docs" / "preregistration" / f"{name}.md").read_text()
        result = text.split("## Result", 1)[1]
        assert "pending" not in result.lower(), name
        links = re.findall(r"results/[\w/.\-]+\.json", result)
        assert links, name
        for link in links:
            assert (ROOT / link).is_file(), link
        assert re.search(r"Overall:\s*(met|partly met|missed)", result), name


def test_release_notes_and_changelog_exist():
    notes = (ROOT / "docs" / "launch" / "launch1.md").read_text()
    for heading in ("## What shipped", "## What did not work", "## How to reproduce"):
        assert heading in notes, heading
    assert "## [1.0.0]" in (ROOT / "CHANGELOG.md").read_text()


def test_full_mode_runs_in_a_clean_environment_and_has_no_secrets():
    text = (ROOT / GATE).read_text()
    assert "env -i" in text or "clean_env" in text
    assert "--full" in text
    for banned in ("GITHUB_TOKEN", "API_KEY", "os.environ["):
        assert banned not in text, banned
