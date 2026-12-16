"""Launch 3: the evidence-base launch passes scripts/launch_gate.py, its notes state every miss and
the measured X6 improvement, and the lab's decision records are final."""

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
X6B = ROOT / "results" / "agentguard" / "x6b_upgrades_e3.json"
NOTES = ROOT / "docs" / "launch" / "launch3.md"
LAB_ADRS = ("003", "004", "005", "006", "007", "008", "009", "010")
PREREGS = {
    "m3-leaderboard": ["results/lab/m3_leaderboard.json", "results/lab/m3_leaderboard_real.json"],
    "m4-decision": ["results/lab/m4_decision.json", "results/lab/m4_decision_real.json"],
    "m4-conformal": ["results/lab/m4_conformal.json", "results/lab/m4_conformal_real.json"],
    "m5-selection-bias": ["results/lab/m5_selection_bias.json"],
    "m5-queue": ["results/lab/m5_queue.json"],
    "m6-redteam": ["results/lab/m6_redteam.json"],
    "m6-memos": ["results/lab/m6_memos.json"],
    "x6-upgrades": ["results/agentguard/x6_upgrades.json"],
    "x6b-upgrades-e3": ["results/agentguard/x6b_upgrades_e3.json"],
}


def clean_env(home: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin",
        "HOME": str(home),
        "LANG": "C.UTF-8",
    }


def run_gate(repo: Path, *args: str, home: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, GATE, "--launch", "3", *args],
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


def test_launch3_gate_passes_on_a_fresh_clone_with_an_empty_environment(clone, tmp_path):
    out = tmp_path / "report.json"
    run = run_gate(clone, "--json", str(out), home=home_for(tmp_path))
    assert run.returncode == 0, run.stdout + run.stderr
    report = json.loads(out.read_text())
    assert report["launch"] == 3 and report["go"] is True
    assert all(c["ok"] for c in report["checks"])


# --------------------------------------------------------------------- what makes it a no-go


def test_the_gate_requires_the_lab_decision_records():
    assert load_gate().ADR_IDS[3] == LAB_ADRS


def test_a_missing_lab_decision_record_is_a_no_go(scratch, tmp_path):
    next((scratch / "docs" / "decisions").glob("ADR-008-*.md")).unlink()
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "ADR-008" in run.stdout


def test_a_pending_x6b_result_is_a_no_go(scratch, tmp_path):
    p = scratch / "docs" / "preregistration" / "x6b-upgrades-e3.md"
    text = p.read_text()
    p.write_text(re.sub(r"(## Result\n).*?(?=\n## |\Z)", r"\1pending\n", text, flags=re.S))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and "x6b-upgrades-e3" in run.stdout


def test_release_notes_that_hide_a_miss_are_a_no_go(scratch, tmp_path):
    misses = sorted(set(load_gate().missed(ROOT, 3)))
    assert misses, "launch 3 has known misses (x6b friction, m6 red-team); the gate must find them"
    f = scratch / "docs" / "launch" / "launch3.md"
    f.write_text(f.read_text().replace(f"`{misses[0]}`", "(removed)"))
    run = run_gate(scratch, home=home_for(tmp_path))
    assert run.returncode == 1 and misses[0] in run.stdout


def test_the_known_misses_are_found_in_the_results_files():
    found = set(load_gate().missed(ROOT, 3))
    assert "x6b_upgrades_e3: 3b_total_friction_both" in found
    assert "m6_redteam: retraining.pass" in found
    assert "m5_queue: overload_gain.pass" in found


# --------------------------------------------------------------------- the content it guards


@pytest.mark.parametrize("pid", sorted(PREREGS))
def test_every_launch3_preregistration_links_its_results_and_states_a_verdict(pid):
    text = (ROOT / "docs" / "preregistration" / f"{pid}.md").read_text()
    result = re.search(r"^## Result\n(.*?)(?=^## |\Z)", text, re.M | re.S).group(1)
    assert "pending" not in result.lower()
    for link in PREREGS[pid]:
        assert link in result, link
    assert re.search(r"Overall:\s*(met|partly met|missed)", result)


def test_release_notes_report_the_measured_x6_improvement_from_its_results_file():
    notes = NOTES.read_text()
    m = json.loads(X6B.read_text())["metrics"]
    diff = m["macro_catch_rate_difference"]
    for value in (diff["value"], diff["ci_low"], diff["ci_high"]):
        assert f"{value:.4f}" in notes, value
    assert "results/agentguard/x6b_upgrades_e3.json" in notes
    assert "results/agentguard/x6_upgrades.json" in notes
    assert str(m["enable_upgrades_by_default"]["value"]).lower() in notes.lower()


def test_release_notes_and_changelog_exist():
    notes = NOTES.read_text()
    for heading in ("## What shipped", "## What did not work", "## How to reproduce"):
        assert heading in notes, heading
    assert "## [3.0.0]" in (ROOT / "CHANGELOG.md").read_text()
