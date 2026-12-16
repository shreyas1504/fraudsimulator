"""m7-app: the lab pages (results overview, leaky vs honest, leaderboard, decision lab, queue
simulator), every page smoke-tested, and the deploy files for a free host."""

from __future__ import annotations

import ast
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app"
sys.path.insert(0, str(APP))

from shell import BANNER  # noqa: E402

PAGES = sorted([APP / "Home.py", *(APP / "pages").glob("*.py")])
LAB_PAGES = {
    "lab_results_overview.py",
    "lab_leaky_vs_honest.py",
    "lab_leaderboard.py",
    "lab_decision_lab.py",
    "lab_queue_simulator.py",
}
LAB = ROOT / "results" / "lab"


def run_page(path: Path, timeout: int = 60) -> AppTest:
    at = AppTest.from_file(str(path), default_timeout=timeout).run()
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
    parts += [str(m.value) for m in at.metric] + [str(m.label) for m in at.metric]
    for df in at.dataframe:
        parts.append(df.value.to_string())
    return "\n".join(parts)


@pytest.fixture
def results(tmp_path, monkeypatch):
    d = tmp_path / "results"
    (d / "lab").mkdir(parents=True)
    monkeypatch.setenv("AGENTGUARD_RESULTS_DIR", str(d))
    return d


def copy_lab(results: Path, name: str, edit=None) -> dict:
    env = json.loads((LAB / name).read_text())
    if edit:
        edit(env)
    (results / "lab" / name).write_text(json.dumps(env))
    return env


def test_all_five_lab_pages_exist():
    assert {p.name for p in PAGES} >= LAB_PAGES


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_every_page_renders_with_the_committed_results(page, monkeypatch):
    monkeypatch.delenv("AGENTGUARD_RESULTS_DIR", raising=False)
    at = run_page(page)
    assert any(BANNER in str(w.value) for w in at.warning)
    assert not at.error, [e.value for e in at.error]


@pytest.mark.parametrize("name", sorted(LAB_PAGES))
def test_lab_pages_say_what_to_run_when_results_are_missing(name, results):
    at = run_page(APP / "pages" / name)
    shown = texts(at)
    assert "make reproduce" in shown, shown


def test_leaky_vs_honest_shows_the_files_numbers_and_provenance(results):
    def edit(env):
        env["metrics"]["honest_pr_auc"]["value"] = 0.4321
        env["provenance"]["seed"] = 9876

    env = copy_lab(results, "m1_leaky_vs_honest.json", edit)
    shown = texts(run_page(APP / "pages" / "lab_leaky_vs_honest.py"))
    assert "0.4321" in shown
    assert "9876" in shown and env["provenance"]["git_sha"][:7] in shown
    assert "label_copy" in shown  # the ablation table


def test_leaderboard_rows_come_from_the_metric_names():
    from shell.lab import datasets, leaderboard_rows

    env = json.loads((LAB / "m3_leaderboard.json").read_text())
    assert datasets(env, "_pr_auc", exclude=("prior_floor",)) == ["simulator"]
    rows = leaderboard_rows(env, "simulator")
    assert {r["model"] for r in rows} == {
        "isolation_forest",
        "lightgbm",
        "logreg",
        "random_forest",
        "xgboost",
    }
    values = [env["metrics"][f"simulator_{r['model']}_pr_auc"]["value"] for r in rows]
    assert values == sorted(values, reverse=True)
    assert rows[0]["model"] == env["metrics"]["simulator_winner"]["value"]


def test_leaderboard_page_lists_every_dataset_and_the_winner(results):
    copy_lab(results, "m3_leaderboard.json")
    real = copy_lab(results, "m3_leaderboard_real.json")
    at = run_page(APP / "pages" / "lab_leaderboard.py")
    options = at.selectbox[0].options
    assert any("paysim" in o for o in options) and any("simulator" in o for o in options)
    paysim = next(o for o in options if "paysim" in o)
    shown = texts(at.selectbox[0].select(paysim).run())
    assert real["metrics"]["paysim_winner"]["value"] in shown


def test_decision_lab_thresholds_follow_the_m4_cost_functions():
    import numpy as np
    from shell.lab import action_thresholds

    from fraudlab.decision.costs import cheapest, load_costs

    cost = load_costs()
    amount = 120.0
    t = action_thresholds(cost, amount)
    assert 0.0 < t["step_up"] <= t["decline"] <= 1.0
    eps = 1e-3
    below, above = cheapest(
        np.array([t["step_up"] - eps, t["step_up"] + eps]), np.array([amount] * 2), cost
    )
    assert below == 0 and above >= 1
    pricier = action_thresholds(load_costs(decline_cost=cost.decline_cost * 4), amount)
    assert pricier["decline"] > t["decline"]


def test_decision_lab_page_recomputes_when_costs_change(results):
    copy_lab(results, "m4_decision.json")
    at = run_page(APP / "pages" / "lab_decision_lab.py")
    before = texts(at)
    decline = next(s for s in at.number_input if "decline" in s.label.lower())
    after = texts(decline.set_value(decline.value * 4).run())
    assert before != after
    assert "three_way" in before  # the file's policy table


def test_queue_page_shows_gains_by_utilisation_from_the_file(results):
    from shell.lab import queue_rows

    env = copy_lab(results, "m5_queue.json")
    rows = queue_rows(env)
    rhos = sorted(
        float(k.rsplit("_", 1)[1])
        for k in env["metrics"]
        if k.startswith("gain_expected_loss_vs_fifo_rho_")
    )
    assert [r["utilisation"] for r in rows] == rhos
    shown = texts(run_page(APP / "pages" / "lab_queue_simulator.py"))
    assert "analysts" in shown


def test_results_overview_counts_preregistered_criteria(results):
    from shell.lab import criteria_summary

    env = {
        "metrics": {
            "preregistered_criteria": {
                "value": {
                    "a": True,
                    "b": {"pass": False},
                    "c": {"x": {"pass": True}},
                    "note": "text",
                }
            }
        }
    }
    assert criteria_summary(env) == (2, 3)
    assert criteria_summary({"metrics": {}}) is None
    copy_lab(results, "m1_leaky_vs_honest.json")
    copy_lab(results, "m5_queue.json")
    shown = texts(run_page(APP / "pages" / "lab_results_overview.py"))
    assert "m1-leaky-vs-honest" in shown and "m5-queue-rerun" in shown


def test_no_page_asks_for_an_upload():
    for page in PAGES:
        assert "file_uploader" not in page.read_text(), page.name


NUM = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?(?![\w.])")


@pytest.mark.parametrize(
    "src",
    sorted([APP / "shell" / "lab.py", *((APP / "pages" / n) for n in LAB_PAGES)]),
    ids=lambda p: p.name,
)
def test_lab_sources_have_no_hard_coded_numbers_or_network(src):
    """No number in any displayed string; the helpers carry no float constants either (pages may
    use widget bounds such as 0.0)."""
    text = src.read_text()
    strict = src.name == "lab.py"
    bad = [
        (n.lineno, n.value)
        for n in ast.walk(ast.parse(text))
        if isinstance(n, ast.Constant)
        and not isinstance(n.value, bool)
        and (
            (strict and isinstance(n.value, float))
            or (isinstance(n.value, str) and NUM.search(n.value))
        )
    ]
    assert not bad, bad
    for banned in ("requests", "urllib", "httpx", "os.environ[", "api_key", "API_KEY"):
        assert banned not in text, banned


def test_deploy_files_for_streamlit_cloud_and_a_hugging_face_space():
    doc = (ROOT / "docs" / "deploy.md").read_text()
    for needle in (
        "Streamlit Community Cloud",
        "Hugging Face",
        "app/Home.py",
        "app/requirements.txt",
        "D-12",
    ):
        assert needle in doc, needle
    reqs = (APP / "requirements.txt").read_text()
    assert "[product,app]" in reqs
    docker = (APP / "Dockerfile").read_text()
    assert "app/Home.py" in docker and "7860" in docker
    for text in (doc, reqs, docker):
        assert "secret" not in text.lower() or "no secret" in text.lower()


def test_the_manual_deploy_step_is_logged_as_d12():
    text = (ROOT / ".agents" / "DECISIONS_NEEDED.md").read_text()
    block = text.split("## D-12", 1)[1].split("\n## ", 1)[0]
    assert "deploy" in block.lower() and "url" in block.lower()


def test_figures_resolve_relative_to_the_results_folder(results):
    from shell.lab import figure_path

    env = copy_lab(results, "m1_leaky_vs_honest.json")
    assert figure_path(env) is None
    fig = results / "lab" / "figures" / "m1_waterfall.png"
    fig.parent.mkdir()
    shutil.copy(LAB / "figures" / "m1_waterfall.png", fig)
    assert figure_path(env) == fig


def test_experiment_artifacts_are_not_reported_as_broken_results(results):
    from shell import load_results

    from contracts.results import build_envelope, write_results

    env = build_envelope(
        task="t",
        experiment="e",
        seed=1,
        config={},
        data_paths=[],
        metrics={"m": {"value": 1}},
        preregistration=None,
        limitations=[],
        runtime_seconds=0,
    )
    write_results(results / "lab" / "exp.json", env)
    (results / "lab" / "exp").mkdir()
    (results / "lab" / "exp" / "model.json").write_text(json.dumps({"learner": "x"}))
    (results / "bench_manifest.json").write_text(json.dumps({"splits": []}))
    (results / "wrong.json").write_text(json.dumps({"hello": "world"}))
    loaded = load_results(results)
    assert [i.path.name for i in loaded.ok] == ["exp.json"]
    assert [p.name for p, _ in loaded.problems] == ["wrong.json"]
