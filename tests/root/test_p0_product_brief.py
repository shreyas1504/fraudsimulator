"""P0 gate: product brief, licensing, repo hygiene, package split."""

from __future__ import annotations

import importlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    return [line for line in out.splitlines() if line]


def test_duplicate_gitignore_with_trailing_space_is_gone():
    assert not (ROOT / ".gitignore ").exists()
    assert ".gitignore " not in tracked_files()
    assert (ROOT / ".gitignore").exists()


def test_no_pycache_committed():
    bad = [f for f in tracked_files() if "__pycache__" in f or f.endswith(".pyc")]
    assert bad == []


def test_gitignore_covers_generated_state():
    text = (ROOT / ".gitignore").read_text()
    for needle in ["__pycache__", ".venv", "data/raw", "lake/", "*.csv", ".agents/STOP"]:
        assert needle in text, needle


def test_license_is_apache_2_for_code():
    text = (ROOT / "LICENSE").read_text()
    assert "Apache License" in text and "Version 2.0, January 2004" in text


def test_data_license_is_cc_by():
    text = (ROOT / "LICENSE-DATA").read_text()
    assert "Attribution 4.0 International" in text
    notice = (ROOT / "LICENSES.md").read_text()
    assert "Apache-2.0" in notice and "CC-BY-4.0" in notice


def test_prd_has_required_sections():
    prd = (ROOT / "docs" / "PRD.md").read_text()
    for heading in [
        "Thesis",
        "Personas",
        "Jobs to be done",
        "North-star metric",
        "Anti-goals",
    ]:
        assert re.search(rf"^#+\s+.*{heading}", prd, re.M | re.I), heading
    assert "Agents can pay now. Who checks they should?" in prd


def test_prd_preregisters_north_star_threshold():
    prd = (ROOT / "docs" / "PRD.md").read_text()
    # Pre-registered, numeric, with the friction budget stated.
    assert re.search(r"2 human confirmations per 1,000", prd)
    assert re.search(r"macro-average catch rate\D+0\.90", prd)
    assert re.search(r"[Pp]re-registered", prd)
    assert re.search(r"(?i)commit.*before.*(run|evaluat)", prd)


def test_packages_are_split():
    for pkg in ["agentguard", "fraudlab"]:
        mod = importlib.import_module(pkg)
        assert hasattr(mod, "__version__")
    assert (
        importlib.import_module("agentguard").__file__
        != importlib.import_module("fraudlab").__file__
    )


def test_project_is_renamed_to_agentguard():
    pyproject = (ROOT / "pyproject.toml").read_text() if (ROOT / "pyproject.toml").exists() else ""
    readme = (ROOT / "README.md").read_text()
    assert 'name = "agentguard"' in pyproject
    assert readme.lstrip().startswith("# AgentGuard")
    # The legacy story is preserved, not deleted.
    assert (ROOT / "legacy" / "fraud_engine.py").exists()
    assert not (ROOT / "fraud_engine.py").exists()
    assert not (ROOT / "app.py").exists()


def test_rename_instructions_exist_and_are_not_executed():
    text = (ROOT / "docs" / "RENAME.md").read_text()
    assert "gh repo rename agentguard" in text
    assert "git remote set-url origin" in text
