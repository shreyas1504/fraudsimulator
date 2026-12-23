"""Launch 4 go/no-go, plus the bookkeeping that ships with it."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import yaml

from scripts import launch_gate

ROOT = Path(__file__).resolve().parents[3]
SHA = re.compile(r"\b[0-9a-f]{7,40}\b")


def test_launch_gate_launch_4_is_go():
    r = subprocess.run(
        [sys.executable, "scripts/launch_gate.py", "--launch", "4"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "[ok  ] site" in r.stdout and "launch 4: GO" in r.stdout


def test_launch_4_names_its_decision_records_and_release_notes():
    assert launch_gate.ADR_IDS[4] == ("019", "020")
    assert launch_gate.check_adrs(ROOT, 4) == []
    assert "## [4.0.0]" in (ROOT / "CHANGELOG.md").read_text()
    assert (ROOT / "docs" / "launch" / "launch4.md").is_file()


def test_the_site_check_applies_from_launch_4_and_names_what_is_missing(tmp_path):
    assert launch_gate.check_site(tmp_path, 3) == []
    problems = launch_gate.check_site(tmp_path, 4)
    assert "site/index.md is missing" in problems
    assert "docs/launch/video-script.md is missing" in problems
    assert "mkdocs.yml is missing" in problems


def decisions() -> str:
    return (ROOT / ".agents" / "DECISIONS_NEEDED.md").read_text()


def entry(text: str, title_word: str) -> str:
    for block in re.split(r"^(?=## )", text, flags=re.M):
        if block.startswith("## D-") and title_word.lower() in block.splitlines()[0].lower():
            return block
    raise AssertionError(f"no decision entry about {title_word}")


def test_zenodo_video_and_pages_are_logged_as_owner_steps_with_exact_steps():
    for word in ("Zenodo", "video", "GitHub Pages"):
        block = entry(decisions(), word)
        assert "status: open" in block.splitlines()[0]
        assert "1. " in block and "2. " in block and "did not attempt" in block


def test_every_old_request_is_marked_done_with_the_commit_that_resolved_it():
    text = (ROOT / ".agents" / "requests.md").read_text()
    headers = [ln for ln in text.splitlines() if re.match(r"^## REQ-(\d+|A-\d+) ", ln)]
    assert len(headers) >= 16
    for ln in headers:
        assert "status: done" in ln, ln
        assert SHA.search(ln.split("status:", 1)[1]) or "the owner ran" in ln, ln


def test_the_x6_pre_registrations_have_their_results_and_x6b_says_latency_is_left_out():
    for name in ("x6-upgrades", "x6b-upgrades-e3"):
        res = launch_gate.result_section(
            (ROOT / "docs" / "preregistration" / f"{name}.md").read_text()
        )
        assert "pending" not in res.lower() and launch_gate.VERDICT.search(res)
        assert f"results/agentguard/{name.replace('-', '_')}.json" in res
    x6b = launch_gate.result_section(
        (ROOT / "docs" / "preregistration" / "x6b-upgrades-e3.md").read_text()
    )
    assert "volatile" in x6b and "does not enter the overall verdict" in x6b


def make_var(name: str) -> list[str]:
    r = subprocess.run(
        ["make", "-s", f"print-{name}"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return r.stdout.split()


def test_ci_runs_reproduce_as_parallel_parts_that_together_run_all_of_it():
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    job = ci["jobs"]["doctor-reproduce"]
    parts = job["strategy"]["matrix"]["part"]
    assert sorted(parts) == ["reproduce-fast", "reproduce-slow"]
    assert "${{ matrix.part }}" in job["steps"][-1]["run"]
    every = make_var("ALL_EXPERIMENTS")
    fast, slow = make_var("FAST_EXPERIMENTS"), make_var("SLOW_EXPERIMENTS")
    assert slow and fast
    assert sorted(fast + slow) == sorted(every) and not set(fast) & set(slow)
    mk = (ROOT / "Makefile").read_text()
    reproduce = next(ln for ln in mk.splitlines() if ln.startswith("reproduce:"))
    fast_rule = next(ln for ln in mk.splitlines() if ln.startswith("reproduce-fast:"))
    for step in ("serve-reproduce", "incident-reproduce", "readme"):
        assert step in reproduce.split() and step in fast_rule.split(), step
