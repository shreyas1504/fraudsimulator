"""Filling in a pre-registration's Result is allowed after the run; any other edit is not."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from scripts.check_results import prereg_commit_time  # noqa: E402

BODY = "# T\n\n## Hypothesis\nA is better.\n\n## Success threshold\n0.9\n\n## Result\npending\n"
REL = "docs/preregistration/t.md"


def git(repo: Path, *args: str, when: int | None = None) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    if when is not None:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{when} +0000"
    return subprocess.run(
        ["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True
    ).stdout


def commit(repo: Path, text: str, when: int) -> None:
    f = repo / REL
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", f"edit at {when}", when=when)


def repo_with(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    commit(tmp_path, BODY, 1_700_001_000)
    return tmp_path


def test_uncommitted_preregistration_has_no_time(tmp_path):
    git(tmp_path, "init", "-q")
    assert prereg_commit_time(REL, tmp_path) is None


def test_filling_in_the_result_does_not_move_the_goalposts(tmp_path):
    repo = repo_with(tmp_path)
    commit(repo, BODY.replace("pending", "Met. See results/x.json."), 1_700_005_000)
    assert prereg_commit_time(REL, repo) == 1_700_001_000.0


def test_editing_the_threshold_after_the_run_is_detected(tmp_path):
    repo = repo_with(tmp_path)
    commit(repo, BODY.replace("0.9", "0.8"), 1_700_005_000)
    assert prereg_commit_time(REL, repo) == 1_700_005_000.0


def test_a_late_threshold_edit_is_still_detected_after_a_later_result_fill(tmp_path):
    repo = repo_with(tmp_path)
    commit(repo, BODY.replace("0.9", "0.8"), 1_700_005_000)
    commit(repo, BODY.replace("0.9", "0.8").replace("pending", "Missed."), 1_700_009_000)
    assert prereg_commit_time(REL, repo) == 1_700_005_000.0


def test_editing_the_hypothesis_and_result_in_one_commit_counts_as_an_edit(tmp_path):
    repo = repo_with(tmp_path)
    commit(
        repo, BODY.replace("A is better", "B is better").replace("pending", "Met."), 1_700_007_000
    )
    assert prereg_commit_time(REL, repo) == 1_700_007_000.0
