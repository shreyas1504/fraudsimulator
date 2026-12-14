"""REQ-7: coverage of a task's gate is measured on the task's own modules (board spec)."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def board_task(task_id: str) -> dict:
    board = json.loads((ROOT / ".agents" / "board.json").read_text())
    return next(t for t in board["tasks"] if t["id"] == task_id)


def card_gate(task_id: str) -> dict:
    text = (ROOT / ".agents" / "tasks" / f"{task_id}.md").read_text()
    block = text.split("## Gate", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    return json.loads(block)


def test_m2b_metrics_measures_coverage_of_its_own_module_only():
    assert board_task("m2b-metrics")["gate"]["coverage"]["paths"] == ["pipeline/bench.py"]
    assert card_gate("m2b-metrics")["coverage"]["paths"] == ["pipeline/bench.py"]


def test_m2b_chaos_measures_coverage_of_its_own_module_only():
    assert board_task("m2b-chaos")["gate"]["coverage"]["paths"] == ["streaming/chaos.py"]


def test_the_coverage_floor_was_not_lowered():
    for task_id in ("m2b-metrics", "m2b-chaos"):
        assert board_task(task_id)["gate"]["coverage"]["min"] == 80


def test_a_new_task_owned_by_claude_a_fixes_the_fixture_hash():
    t = board_task("x2b-portable-fixture-hash")
    assert t["owner"] == "claude-a"
    assert "x2b-intent-v2" in t["depends_on"]
    assert (ROOT / ".agents" / "tasks" / "x2b-portable-fixture-hash.md").is_file()
