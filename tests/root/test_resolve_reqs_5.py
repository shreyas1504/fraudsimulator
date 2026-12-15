"""REQ-10 (single-file coverage without importing the module early) and REQ-11 (x6 card and X6b)."""

from __future__ import annotations

import configparser
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import run_gate as rg  # noqa: E402


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "mod.py").write_text(
        "def used():\n    return 1\n\n\ndef unused():\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n"
    )
    (tmp_path / "pkg" / "full.py").write_text("def g():\n    return 2\n")
    (tmp_path / "pkg" / "sibling.py").write_text("def s():\n    return 3\n")
    (tmp_path / "t").mkdir()
    (tmp_path / "t" / "test_m.py").write_text(
        "from pkg.full import g\nfrom pkg.mod import used\n\n\n"
        "def test_u():\n    assert used() == 1 and g() == 2\n"
    )
    return tmp_path


def rc_of(args: list[str]) -> configparser.ConfigParser:
    rc = next(a.split("=", 1)[1] for a in args if a.startswith("--cov-config="))
    cp = configparser.ConfigParser()
    cp.read(rc)
    return cp


# --------------------------------------------------------------------------- argument building


def test_directories_only_keep_the_plain_cov_flags(tree):
    assert rg.cov_args(tree, ["pkg"], tree) == ["--cov=pkg"]


def test_a_file_is_measured_by_path_never_by_module_name(tree):
    args = rg.cov_args(tree, ["pkg/mod.py"], tree)
    assert "--cov=pkg" in args
    assert not any(a == "--cov=pkg.mod" for a in args)
    cp = rc_of(args)
    assert "pkg/mod.py" in cp["report"]["include"]
    assert "pkg" in cp["run"]["source"]


def test_mixed_paths_report_only_what_the_card_lists(tree):
    (tree / "other").mkdir()
    (tree / "other" / "x.py").write_text("x = 1\n")
    cp = rc_of(rg.cov_args(tree, ["pkg/mod.py", "other"], tree))
    include = cp["report"]["include"].split()
    assert "pkg/mod.py" in include and "other/*" in include
    assert not any("sibling" in i for i in include)


def test_branch_coverage_is_kept_as_in_pyproject(tree):
    assert rc_of(rg.cov_args(tree, ["pkg/mod.py"], tree))["run"]["branch"].lower() == "true"


# --------------------------------------------------------------------------- end to end


def gate_run(tree: Path, paths: list[str]) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "pytest", "-q", "t", *rg.cov_args(tree, paths, tree)]
    cmd += ["--cov-report=term-missing", "--cov-fail-under=80", "-p", "no:cacheprovider"]
    return subprocess.run(
        cmd,
        cwd=tree,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(tree), "PATH": "/usr/bin:/bin"},
    )


def test_a_barely_covered_file_fails_the_floor(tree):
    r = gate_run(tree, ["pkg/mod.py"])
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "pkg/mod.py" in out and "Total coverage" in out
    assert "sibling" not in out


def test_a_fully_covered_file_passes_without_its_siblings_counting(tree):
    r = gate_run(tree, ["pkg/full.py"])
    out = r.stdout + r.stderr
    assert r.returncode == 0, out
    assert "No data to report" not in out


def test_a_file_never_imported_counts_as_zero_not_as_no_data(tree):
    r = gate_run(tree, ["pkg/sibling.py"])
    out = r.stdout + r.stderr
    assert r.returncode != 0 and "No data to report" not in out


def test_req10_numpy_tests_collect_with_single_file_coverage(tmp_path):
    """The failure claude-a hit: `--cov=agentguard.decision` broke every test module importing NumPy."""
    cmd = [sys.executable, "-m", "pytest", "-q", "tests/agentguard/x3_eval/test_generate.py"]
    cmd += rg.cov_args(ROOT, ["agentguard/decision.py"], tmp_path)
    cmd += ["--cov-report=term", "-p", "no:cacheprovider"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=600)
    out = r.stdout + r.stderr
    assert "cannot load module more than once" not in out
    assert "passed" in out and "agentguard/decision.py" in out
    assert "agentguard/layers" not in out


# --------------------------------------------------------------------------- REQ-11


def board() -> dict:
    return {t["id"]: t for t in json.loads((ROOT / ".agents" / "board.json").read_text())["tasks"]}


def test_x6_acceptance_records_failures_with_the_upgrades_on_instead_of_requiring_none():
    card = (ROOT / ".agents" / "tasks" / "x6-upgrades.md").read_text()
    assert "with the upgrades off" in card
    assert "recorded" in card
    assert (
        "Interfaces unchanged: all X2 and X3 tests still pass with the upgrades enabled and disabled"
        not in card
    )


def test_x6b_is_a_new_preregistered_task_on_a_fresh_split():
    t = board()["x6b-upgrades-e3"]
    assert t["owner"] == "claude-a" and "x6-upgrades" in t["depends_on"]
    assert "prereg-x6b-upgrades-e3" in t["depends_on"]
    card = (ROOT / ".agents" / "tasks" / "x6b-upgrades-e3.md").read_text()
    assert "E3" in card


def test_x6_result_is_filled_with_the_regression():
    text = (ROOT / "docs" / "preregistration" / "x6-upgrades.md").read_text()
    result = text.split("## Result", 1)[1].split("\n## ", 1)[0]
    assert "results/agentguard/x6_upgrades.json" in result
    assert re.search(r"Overall:\s*missed", result)
    assert "regression" in result


def test_the_linked_raw_data_does_not_dirty_the_clean_gate_worktree(tmp_path):
    """The merge queue symlinks data/raw into its worktree; the gate's clean-tree check must not see it."""
    repo = tmp_path / "r"
    (repo / "data").mkdir(parents=True)
    (repo / ".gitignore").write_text((ROOT / ".gitignore").read_text())
    real = tmp_path / "raw"
    real.mkdir()
    (repo / "data" / "raw").symlink_to(real, target_is_directory=True)
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "data/raw" not in status
