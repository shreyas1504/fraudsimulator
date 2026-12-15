"""GitHub CI sees the whole git history and the current main, and fails fast instead of hanging."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"
HISTORY_JOBS = ("lint-test", "doctor-reproduce", "ownership", "gate")
RESULTS = "results/lab/m2b_pipeline.json"
PREREG = "docs/preregistration/m2b-metrics.md"


def jobs() -> dict:
    return yaml.safe_load(CI.read_text())["jobs"]


def checkout(job: dict) -> dict:
    return next(s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout"))


def load_check_results(root: Path):
    spec = importlib.util.spec_from_file_location(
        "check_results_ci", ROOT / "scripts" / "check_results.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = root
    return mod


# --------------------------------------------------------------------- the workflow


@pytest.mark.parametrize("name", HISTORY_JOBS)
def test_every_history_job_checks_out_the_full_history(name):
    step = checkout(jobs()[name])
    assert (step.get("with") or {}).get("fetch-depth") == 0, name


def test_ownership_compares_with_main_fetched_at_run_time_not_the_saved_base():
    job = jobs()["ownership"]
    run = "\n".join(s.get("run", "") for s in job["steps"])
    assert "git fetch" in run and "origin" in run and "main" in run
    assert "--base origin/main" in run
    assert "pull_request.base.sha" not in CI.read_text()


@pytest.mark.parametrize("name", sorted(yaml.safe_load(CI.read_text())["jobs"]))
def test_every_job_has_a_time_limit_well_under_githubs_six_hours(name):
    limit = jobs()[name].get("timeout-minutes")
    assert isinstance(limit, int) and 0 < limit <= 120, name


# --------------------------------------------------------------------- check_results on shallow clones


def git(cwd: Path, *args: str, when: float | None = None) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com"}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}
    if when is not None:
        env |= {
            "GIT_AUTHOR_DATE": f"@{int(when)} +0000",
            "GIT_COMMITTER_DATE": f"@{int(when)} +0000",
        }
    return subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def history(tmp_path) -> Path:
    """A repo where the pre-registration was committed before the results, then other work followed."""
    repo = tmp_path / "repo"
    repo.mkdir()
    created = json.loads((ROOT / RESULTS).read_text())["created_at"]
    git(repo, "init", "-q", "-b", "main")
    (repo / PREREG).parent.mkdir(parents=True)
    shutil.copy(ROOT / PREREG, repo / PREREG)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "prereg", when=created - 1000)
    (repo / RESULTS).parent.mkdir(parents=True)
    shutil.copy(ROOT / RESULTS, repo / RESULTS)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "results", when=created + 10)
    (repo / "later.txt").write_text("later work\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "later", when=created + 5000)
    return repo


def test_a_full_clone_passes_the_preregistration_order_check(history):
    cr = load_check_results(history)
    assert cr.check_file(history / RESULTS) == []


def test_a_shallow_clone_says_history_is_missing_instead_of_goalposts_moved(history, tmp_path):
    shallow = tmp_path / "shallow"
    git(tmp_path, "clone", "-q", "--depth", "1", history.as_uri(), str(shallow))
    assert git(shallow, "rev-parse", "--is-shallow-repository") == "true"
    cr = load_check_results(shallow)
    problems = cr.check_file(shallow / RESULTS)
    assert problems, "a shallow clone cannot prove the order, so it must not pass silently"
    text = " ".join(problems)
    assert "goalposts" not in text
    assert "shallow" in text and "fetch-depth: 0" in text


def test_a_real_edit_above_the_result_section_is_still_caught(history):
    created = json.loads((ROOT / RESULTS).read_text())["created_at"]
    p = history / PREREG
    p.write_text(p.read_text().replace("## Success threshold", "## Success threshold\nMoved.", 1))
    git(history, "commit", "-qam", "move the goalposts", when=created + 9000)
    cr = load_check_results(history)
    assert any("goalposts moved" in m for m in cr.check_file(history / RESULTS))
