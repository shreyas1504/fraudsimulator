"""README numbers: generated from results/**/*.json; drift and untraceable numbers fail."""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import gen_readme as gr  # noqa: E402

from contracts.results import build_envelope, write_results  # noqa: E402

START, END = gr.START, gr.END

HEADLINES = {
    "headlines": [
        {
            "id": "inflation",
            "label": "Leaky minus honest PR-AUC",
            "file": "results/lab/m1.json",
            "metric": "inflation",
            "required": ["leaky", "honest", "inflation"],
        },
        {
            "id": "catch",
            "label": "Macro catch rate",
            "file": "results/agentguard/x3.json",
            "metric": "macro_catch",
            "required": ["macro_catch", "confirmations"],
        },
    ]
}


def env(task, metrics):
    return build_envelope(
        task=task,
        experiment=task,
        seed=1,
        config={},
        data_paths=[],
        metrics=metrics,
        preregistration=None,
        limitations=["x"],
        runtime_seconds=0.0,
    )


@pytest.fixture
def root(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "readme_headlines.yaml").write_text(yaml.safe_dump(HEADLINES))
    (tmp_path / "README.md").write_text(f"# T\n\nintro\n\n{START}\nplaceholder\n{END}\n\ntail\n")
    return tmp_path


def put_m1(root, inflation=0.2346, ci=(0.2001, 0.2602)):
    write_results(
        root / "results/lab/m1.json",
        env(
            "m1",
            {
                "leaky": {"value": 0.99},
                "honest": {"value": 0.7655},
                "inflation": {"value": inflation, "ci_low": ci[0], "ci_high": ci[1], "n": 5000},
            },
        ),
    )


def test_missing_results_render_as_pending_never_a_number(root):
    block = gr.render_block(root)
    assert (
        block.count("| pending | pending |") == 2
    )  # one row per headline, value and data both pending
    assert not re.search(r"\d\.\d", block)  # no decimal number anywhere


def test_values_and_ci_come_from_the_results_file(root):
    put_m1(root)
    block = gr.render_block(root)
    assert "0.2346" in block and "0.2001" in block and "0.2602" in block
    assert "results/lab/m1.json" in block and "simulated" in block


def test_update_then_check_passes_and_changed_results_fail(root):
    put_m1(root)
    gr.update_readme(root)
    assert gr.check(root) == []
    put_m1(root, inflation=0.3)  # a results value changes, README not regenerated
    problems = gr.check(root)
    assert any("out of date" in p for p in problems)
    gr.update_readme(root)
    assert gr.check(root) == []


def test_update_preserves_text_outside_the_markers(root):
    gr.update_readme(root)
    text = (root / "README.md").read_text()
    assert text.startswith("# T\n\nintro\n\n") and text.endswith("\ntail\n")
    assert text.count(START) == 1 and text.count(END) == 1


def test_update_is_idempotent(root):
    put_m1(root)
    gr.update_readme(root)
    first = (root / "README.md").read_text()
    gr.update_readme(root)
    assert (root / "README.md").read_text() == first


def test_missing_markers_are_reported(root):
    (root / "README.md").write_text("# nothing\n")
    assert any("markers" in p for p in gr.check(root))


def test_handwritten_result_number_in_readme_is_untraceable(root):
    put_m1(root)
    gr.update_readme(root)
    (root / "README.md").write_text((root / "README.md").read_text() + "\nWe got 0.9871 catch.\n")
    problems = gr.check(root)
    assert any("0.9871" in p and "README.md" in p for p in problems)


def test_numbers_that_match_a_results_value_are_traceable(root):
    put_m1(root)
    gr.update_readme(root)
    (root / "docs" / "story.md").write_text("Inflation was 0.2346, or 23.4%.\n")
    # 0.2346 is in results; as a percentage it rounds to 23.5%, so 23.4% is untraceable
    problems = gr.check(root)
    assert any("23.4%" in p for p in problems) and not any("0.2346" in p for p in problems)
    (root / "docs" / "story.md").write_text("Inflation was 0.2346, or 23.5%.\n")
    assert gr.check(root) == []


def test_targets_code_blocks_and_versions_are_not_flagged(root):
    gr.update_readme(root)
    (root / "docs" / "notes.md").write_text(
        "Goal: catch >= 0.90 <!-- target -->\n"
        "```\nratio 0.12345\n```\n"
        "Version v1.0.0 and Python 3.12; 50 ms budget.\n"
    )
    assert gr.check(root) == []


def test_preregistration_plan_and_prd_are_exempt(root):
    gr.update_readme(root)
    (root / "docs" / "preregistration").mkdir()
    (root / "docs" / "preregistration" / "x.md").write_text("threshold 0.9500\n")
    (root / "docs" / "PLAN.md").write_text("x 0.1234\n")
    (root / "docs" / "PRD.md").write_text("x 0.1234\n")
    assert gr.check(root) == []


def test_require_checks_required_metrics_exist(root):
    assert any("missing" in p for p in gr.require(root, ["results/lab/m1.json"]))
    write_results(root / "results/lab/m1.json", env("m1", {"leaky": {"value": 1.0}}))
    problems = gr.require(root, ["results/lab/m1.json"])
    assert any("honest" in p for p in problems) and any("inflation" in p for p in problems)
    put_m1(root)
    assert gr.require(root, ["results/lab/m1.json"]) == []


def test_require_rejects_files_not_in_the_headline_spec(root):
    assert any("not in" in p for p in gr.require(root, ["results/other.json"]))


def test_cli_check_and_update(root):
    import subprocess

    py = sys.executable
    script = str(ROOT / "scripts" / "gen_readme.py")
    put_m1(root)
    r = subprocess.run([py, script, "--root", str(root), "--check"], capture_output=True, text=True)
    assert r.returncode == 1 and "out of date" in r.stderr
    assert subprocess.run([py, script, "--root", str(root)], capture_output=True).returncode == 0
    r = subprocess.run([py, script, "--root", str(root), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


# ----------------------------------------------------------------- the real repository


def test_real_headline_spec_is_well_formed():
    spec = yaml.safe_load((ROOT / "docs" / "readme_headlines.yaml").read_text())
    for h in spec["headlines"]:
        assert {"id", "label", "file", "metric", "required"} <= set(h)
        assert h["metric"] in h["required"]
        assert h["file"].startswith("results/") and h["file"].endswith(".json")


def test_real_repository_readme_is_current_and_traceable():
    assert gr.check(ROOT) == []


def test_json_files_in_results_are_not_modified_by_the_generator(root):
    put_m1(root)
    before = (root / "results/lab/m1.json").read_bytes()
    gr.update_readme(root)
    assert (root / "results/lab/m1.json").read_bytes() == before
    shutil.rmtree(root / "results")
    assert json.loads(json.dumps(HEADLINES))  # sanity


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        ({"value": None}, "n/a"),
        ({"value": True}, "True"),
        ({"value": 12345}, "12,345"),
        ({"value": "text"}, "text"),
        ({"value": 0.5, "ci_low": 0.25, "ci_high": 0.75}, "0.5000 [0.2500, 0.7500]"),
    ],
)
def test_format_metric_cases(metric, expected):
    assert gr.format_metric(metric) == expected


def test_invalid_results_file_is_treated_as_pending_and_rejected_by_require(root):
    (root / "results/lab").mkdir(parents=True)
    (root / "results/lab/m1.json").write_text("{broken")
    assert gr.render_block(root).count("| pending | pending |") == 2
    assert any(
        "not a valid results envelope" in p for p in gr.require(root, ["results/lab/m1.json"])
    )


def test_cli_require_reports_problems_and_exit_code(root):
    import subprocess

    script = str(ROOT / "scripts" / "gen_readme.py")
    cmd = [sys.executable, script, "--root", str(root), "--require", "results/lab/m1.json"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 1 and "missing" in r.stderr
    put_m1(root)
    assert subprocess.run(cmd, capture_output=True).returncode == 0


def test_update_without_markers_exits(root):
    (root / "README.md").write_text("no markers\n")
    with pytest.raises(SystemExit):
        gr.update_readme(root)
