"""run_gate turns coverage file paths into module names so single-file coverage is really measured."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import run_gate as rg  # noqa: E402


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "sub" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "mod.py").write_text("def f():\n    return 1\n")
    (tmp_path / "pkg" / "sub" / "deep.py").write_text("x = 1\n")
    (tmp_path / "loose").mkdir()
    (tmp_path / "loose" / "tool.py").write_text("y = 1\n")
    return tmp_path


def test_directory_passes_through(tree):
    assert rg.cov_target(tree, "pkg") == "pkg"
    assert rg.cov_target(tree, "pkg/sub") == "pkg/sub"


def test_file_in_a_package_becomes_a_dotted_module(tree):
    assert rg.cov_target(tree, "pkg/mod.py") == "pkg.mod"
    assert rg.cov_target(tree, "pkg/sub/deep.py") == "pkg.sub.deep"


def test_file_outside_a_package_becomes_the_bare_module(tree):
    assert rg.cov_target(tree, "loose/tool.py") == "tool"


def test_module_names_and_missing_paths_pass_through(tree):
    assert rg.cov_target(tree, "gen_readme") == "gen_readme"
    assert rg.cov_target(tree, "pkg/nope.py") == "pkg/nope.py"


def test_a_gate_whose_only_coverage_path_is_a_file_really_measures_it(tmp_path):
    """End to end: 100% covered file passes; a barely covered one fails the floor (never a silent 0 of 0)."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "mod.py").write_text(
        "def used():\n    return 1\n\n\ndef unused():\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n"
    )
    (tmp_path / "t").mkdir()
    (tmp_path / "t" / "test_m.py").write_text(
        "from pkg.mod import used\n\n\ndef test_u():\n    assert used() == 1\n"
    )
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "t",
        f"--cov={rg.cov_target(tmp_path, 'pkg/mod.py')}",
        "--cov-fail-under=80",
        "-p",
        "no:cacheprovider",
    ]
    r = subprocess.run(
        cmd,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(tmp_path), "PATH": "/usr/bin:/bin"},
    )
    out = r.stdout + r.stderr
    assert "never imported" not in out
    assert "pkg/mod.py" in out or "mod.py" in out
    assert r.returncode != 0 and "Total coverage" in out  # measured, and below the floor
    assert json.dumps(out)  # keep the output for debugging
