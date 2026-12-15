"""REQ-9 (dated pre-registration amendments) and REQ-12 (real-data rerun tasks, the data in the clean gate)."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"


def load_script(name: str):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


check_prereg = load_script("check_prereg")
check_results = load_script("check_results")
merge_queue = load_script("merge_queue")

SECTIONS = [
    "Question",
    "Hypothesis",
    "Metrics",
    "Success threshold",
    "Data and split",
    "Method",
    "Baselines",
    "What would count as a miss",
    "Limitations",
]
BASE = (
    "# Pre-registration: t\n\nStatus: pre-registered\n\n"
    + "".join(f"## {n}\nat least 5\n\n" for n in SECTIONS)
    + "## Result\npending\n"
)
GOOD = """
## Amendments

### A1: a title (2026-12-14)
- Authorised by: the owner, D-10
- Reason: the check was underpowered
- Results seen before this amendment: the official run failed validity
- Changes: the validity check is longer
- Unchanged: everything else
"""


def prereg(tmp_path: Path, extra: str) -> Path:
    p = tmp_path / "p.md"
    p.write_text(BASE + extra)
    return p


# --------------------------------------------------------------------------- amendments


def test_a_complete_amendment_is_accepted(tmp_path):
    assert check_prereg.check(prereg(tmp_path, GOOD)) == []


@pytest.mark.parametrize(
    "label",
    ["Authorised by", "Reason", "Results seen before this amendment", "Changes", "Unchanged"],
)
def test_an_amendment_missing_a_field_is_rejected(tmp_path, label):
    text = "\n".join(ln for ln in GOOD.splitlines() if not ln.startswith(f"- {label}:"))
    problems = check_prereg.check(prereg(tmp_path, text))
    assert any(label in p for p in problems), problems


def test_an_undated_amendment_is_rejected(tmp_path):
    problems = check_prereg.check(prereg(tmp_path, GOOD.replace(" (2026-12-14)", "")))
    assert any("date" in p.lower() for p in problems), problems


def test_an_amendments_section_without_entries_is_rejected(tmp_path):
    problems = check_prereg.check(prereg(tmp_path, "\n## Amendments\nnone\n"))
    assert problems


def test_amendments_do_not_count_as_moving_the_goalposts():
    frozen = check_results._frozen_part(BASE.replace("pending", "") + GOOD)
    assert "Amendments" not in frozen and "A1" not in frozen


def test_amendment_must_not_precede_the_result_section(tmp_path):
    text = BASE.replace("## Result", GOOD.strip() + "\n\n## Result", 1)
    p = tmp_path / "p.md"
    p.write_text(text)
    assert any("after" in x.lower() for x in check_prereg.check(p))


def amendment(name: str) -> str:
    text = (ROOT / "docs" / "preregistration" / f"{name}.md").read_text()
    assert "## Amendments" in text, name
    return text.split("## Amendments", 1)[1]


def test_m5_queue_amendment_fixes_the_new_validity_check_before_the_rerun():
    a = amendment("m5-queue")
    for needle in (
        "2,000,000",
        "10,000",
        "5 independent",
        "4000",
        "4004",
        "5%",
        "Erlang-C",
        "D-10",
    ):
        assert needle in a, needle
    assert "Unchanged:" in a and "2000 to 2099" in a  # policy seeds stay
    assert "withheld" in a  # it says what was seen before amending


def test_m3_amendment_states_the_paysim_rule_before_any_real_run():
    a = amendment("m3-leaderboard")
    for needle in (
        "PaySim",
        "20 legitimate",
        "validation and test",
        "Results seen before this amendment: none",
    ):
        assert needle in a, needle


def test_every_preregistration_still_passes_the_checker():
    files = sorted((ROOT / "docs" / "preregistration").glob("*.md"))
    files = [f for f in files if f.name != "TEMPLATE.md"]
    for f in files:
        assert check_prereg.check(f) == [], f


# --------------------------------------------------------------------------- REQ-12 tasks


def board() -> dict:
    data = json.loads((ROOT / ".agents" / "board.json").read_text())
    return {t["id"]: t for t in data["tasks"]}


REAL = {
    "m5-queue-rerun": ["results/lab/m5_queue.json"],
    "m1-real-ulb": ["results/lab/m1_leaky_vs_honest_ulb.json"],
    "m3-real-data": ["results/lab/m3_leaderboard_real.json"],
    "m4-real-data": ["results/lab/m4_decision_real.json", "results/lab/m4_conformal_real.json"],
}


@pytest.mark.parametrize("task_id", sorted(REAL))
def test_rerun_task_is_on_the_board_for_claude_b(task_id):
    t = board()[task_id]
    assert t["owner"] == "claude-b"
    assert "resolve-reqs-4" in t["depends_on"]
    assert t["gate"]["results"] == REAL[task_id]
    assert (ROOT / ".agents" / "tasks" / f"{task_id}.md").is_file()


def test_real_data_results_do_not_overwrite_the_simulator_results():
    for task_id in ("m1-real-ulb", "m3-real-data", "m4-real-data"):
        for out in board()[task_id]["gate"]["results"]:
            assert out.endswith(("_ulb.json", "_real.json")), out


def test_m4_waits_for_the_real_m3_winner():
    assert "m3-real-data" in board()["m4-real-data"]["depends_on"]


def test_the_datasets_are_pinned():
    manifest = json.loads((ROOT / "data" / "manifest.json").read_text())
    for name in ("ulb", "paysim"):
        assert re.fullmatch(r"[0-9a-f]{64}", manifest["datasets"][name]["sha256"]), name


# --------------------------------------------------------------------------- data in the clean gate


def test_the_clean_gate_worktree_sees_the_local_raw_data(tmp_path):
    main, wt = tmp_path / "main", tmp_path / "wt"
    (main / "data" / "raw").mkdir(parents=True)
    (main / "data" / "raw" / "creditcard.csv").write_text("x")
    wt.mkdir()
    merge_queue.link_local_data(main, wt)
    assert (wt / "data" / "raw" / "creditcard.csv").read_text() == "x"
    assert (wt / "data" / "raw").is_symlink()


def test_no_raw_data_means_nothing_is_linked(tmp_path):
    main, wt = tmp_path / "main", tmp_path / "wt"
    main.mkdir()
    wt.mkdir()
    merge_queue.link_local_data(main, wt)
    assert not (wt / "data").exists()


def test_a_tracked_raw_directory_in_the_worktree_is_left_alone(tmp_path):
    main, wt = tmp_path / "main", tmp_path / "wt"
    (main / "data" / "raw").mkdir(parents=True)
    (wt / "data" / "raw").mkdir(parents=True)
    merge_queue.link_local_data(main, wt)
    assert not (wt / "data" / "raw").is_symlink()


@pytest.mark.parametrize("name", ["m5-queue", "m3-leaderboard"])
@pytest.mark.parametrize("field", check_prereg.AMENDMENT_FIELDS)
def test_each_real_amendment_has_every_required_field_filled_in(name, field):
    entry = amendment(name)
    m = re.search(rf"^-\s+{re.escape(field)}:\s*(\S.*)$", entry, re.M)
    assert m and len(m.group(1)) > 20, (name, field)


@pytest.mark.parametrize("name", ["m5-queue", "m3-leaderboard"])
def test_the_registered_text_above_the_amendment_is_still_there(name):
    text = (ROOT / "docs" / "preregistration" / f"{name}.md").read_text()
    head = text.split("## Amendments", 1)[0]
    assert "Status: pre-registered" in head
    assert "## Success threshold" in head and "## Result" in head
