"""App shell: Home page, results loader, honesty banner, and no hard-coded numbers."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app"
sys.path.insert(0, str(APP))

from shell import BANNER, format_metric, load_results, results_dir  # noqa: E402

from contracts.results import build_envelope, write_results  # noqa: E402

PAGES = sorted([APP / "Home.py", *(APP / "pages").glob("*.py")])


def fake_env(task: str = "t-demo", value: float = 0.9123) -> dict:
    return build_envelope(
        task=task,
        experiment="demo",
        seed=7,
        config={"a": 1},
        data_paths=[],
        metrics={
            "catch_rate": {
                "value": value,
                "ci_low": 0.8801,
                "ci_high": 0.9402,
                "n": 1234,
                "unit": "fraction",
            },
            "note": {"value": "hello"},
        },
        preregistration=None,
        limitations=["toy"],
        runtime_seconds=0.1,
    )


@pytest.fixture
def results(tmp_path, monkeypatch):
    d = tmp_path / "results"
    d.mkdir()
    monkeypatch.setenv("AGENTGUARD_RESULTS_DIR", str(d))
    return d


def run_page(path: Path) -> AppTest:
    at = AppTest.from_file(str(path), default_timeout=30).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def texts(at: AppTest) -> str:
    parts = []
    for kind in (
        "markdown",
        "warning",
        "info",
        "error",
        "success",
        "caption",
        "title",
        "header",
        "subheader",
    ):
        parts += [str(el.value) for el in getattr(at, kind)]
    parts += [str(el.label) for el in at.expander]
    for df in at.dataframe:
        parts.append(df.value.to_string())
    return "\n".join(parts)


# ---------------------------------------------------------------- Home


def test_home_renders_with_banner_and_no_results(results):
    at = run_page(APP / "Home.py")
    assert any(BANNER in str(w.value) for w in at.warning)
    assert "No results yet" in texts(at)


def test_home_shows_values_straight_from_the_results_file(results):
    write_results(results / "demo.json", fake_env())
    at = run_page(APP / "Home.py")
    shown = texts(at)
    for needle in ("t-demo", "catch_rate", "0.9123", "0.8801", "0.9402", "simulated", "hello"):
        assert needle in shown, needle
    assert "No results yet" not in shown


def test_home_changes_when_the_results_change(results):
    write_results(results / "demo.json", fake_env(value=0.5))
    assert "0.5000" in texts(run_page(APP / "Home.py"))
    write_results(results / "demo.json", fake_env(value=0.75))
    shown = texts(run_page(APP / "Home.py"))
    assert "0.7500" in shown and "0.5000" not in shown


def test_home_reports_invalid_result_files_without_crashing(results):
    (results / "broken.json").write_text("{not json")
    (results / "wrong.json").write_text(json.dumps({"hello": "world"}))
    write_results(results / "ok.json", fake_env())
    at = run_page(APP / "Home.py")
    errors = " ".join(str(e.value) for e in at.error)
    assert "broken.json" in errors and "wrong.json" in errors
    assert "t-demo" in texts(at)


def test_home_lists_results_in_subfolders(results):
    (results / "lab").mkdir()
    write_results(results / "lab" / "m1.json", fake_env(task="m1-demo"))
    write_results(results / "top.json", fake_env(task="a-demo"))
    shown = texts(run_page(APP / "Home.py"))
    assert "m1-demo" in shown and "a-demo" in shown


# ---------------------------------------------------------------- the honesty banner


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_page_renders_the_honesty_banner(page, results):
    at = run_page(page)
    assert any(BANNER in str(w.value) for w in at.warning), f"{page.name} is missing the banner"


def test_a_page_using_the_documented_snippet_gets_the_banner(tmp_path, results):
    page = tmp_path / "agent_demo.py"
    page.write_text(
        "import sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, {str(APP)!r})\n"
        "import streamlit as st\n"
        "from shell import start\n"
        "start(st, 'Demo page')\n"
        "st.write('body')\n"
    )
    at = run_page(page)
    assert any(BANNER in str(w.value) for w in at.warning)
    assert any("Demo page" in str(t.value) for t in at.title)


def test_banner_says_simulated_and_not_real():
    assert "simulated" in BANNER.lower() and "real" in BANNER.lower()


# ---------------------------------------------------------------- loader and formatting


def test_results_dir_honours_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTGUARD_RESULTS_DIR", str(tmp_path))
    assert results_dir() == tmp_path
    monkeypatch.delenv("AGENTGUARD_RESULTS_DIR")
    assert results_dir() == ROOT / "results"


def test_load_results_is_sorted_and_validates(results):
    write_results(results / "b.json", fake_env(task="b-task"))
    write_results(results / "a.json", fake_env(task="a-task"))
    (results / "junk.json").write_text("[]")
    loaded = load_results(results)
    assert [r.path.name for r in loaded.ok] == ["a.json", "b.json"]
    assert [p.name for p, _ in loaded.problems] == ["junk.json"]
    assert loaded.ok[0].envelope["task"] == "a-task"


def test_load_results_ignores_gate_evidence_and_non_results(results):
    (results / "gates").mkdir()
    (results / "gates" / "x.json").write_text(json.dumps({"passed": True}))
    (results / "notes.txt").write_text("x")
    loaded = load_results(results)
    assert not loaded.ok and not loaded.problems


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        ({"value": 0.912345}, "0.9123"),
        ({"value": 3}, "3"),
        ({"value": 1234567}, "1,234,567"),
        ({"value": "abc"}, "abc"),
        ({"value": True}, "True"),
        ({"value": None}, "n/a"),
        ({"value": 0.9, "ci_low": 0.8, "ci_high": 0.95}, "0.9000 [0.8000, 0.9500]"),
        ({"value": [1, 2]}, "[1, 2]"),
    ],
)
def test_format_metric(metric, expected):
    assert format_metric(metric) == expected


# ---------------------------------------------------------------- numbers only come from results

NUM = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?(?![\w.])")
ALLOWED_INTS = {0, 1, 2, 3, 4, -1}


def shell_sources() -> list[Path]:
    return [APP / "Home.py", *sorted((APP / "shell").glob("*.py"))]


@pytest.mark.parametrize("src", shell_sources(), ids=lambda p: p.name)
def test_no_hard_coded_numbers_in_displayed_text_or_values(src):
    tree = ast.parse(src.read_text())
    bad = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, bool):
                continue
            if (
                isinstance(v, float)
                or (isinstance(v, int) and v not in ALLOWED_INTS)
                or (isinstance(v, str) and NUM.search(v))
            ):
                bad.append((node.lineno, v))
    assert not bad, f"{src.name}: hard-coded numbers {bad}"


def test_home_has_no_network_or_key_use():
    text = (APP / "Home.py").read_text() + "".join(
        p.read_text() for p in (APP / "shell").glob("*.py")
    )
    for banned in ("requests", "urllib", "httpx", "os.environ[", "api_key", "API_KEY"):
        assert banned not in text, banned
