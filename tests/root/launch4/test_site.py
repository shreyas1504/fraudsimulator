"""The write-up: mkdocs --strict, offline link check, generated results page, traced numbers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from scripts import check_links, gen_readme, gen_site, launch_gate, site_hooks

ROOT = Path(__file__).resolve().parents[3]
REPO = "https://github.com/shreyas1504/fraudsimulator/blob/main/"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    r = check_links.build(out)
    assert r.returncode == 0, r.stdout + r.stderr
    return out


def test_mkdocs_build_strict_succeeds_and_renders_every_page(built):
    for page in launch_gate.SITE_PAGES:
        html = "index.html" if page == "index.md" else f"{page.removesuffix('.md')}/index.html"
        assert (built / html).is_file(), html


def test_the_link_check_passes_on_the_built_site(built):
    problems, external = check_links.check(built)
    assert problems == []
    assert external > 0


def test_the_link_check_runs_end_to_end(capsys):
    assert check_links.main([]) == 0
    assert "0 broken" in capsys.readouterr().out


def test_the_link_check_catches_broken_links_anchors_and_repo_paths(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "index.html").write_text('<h1 id="top">A</h1>')
    (tmp_path / "index.html").write_text(
        '<a href="a/">ok</a><a href="a/#top">ok</a><a href="#">ok</a>'
        '<a href="mailto:x@example.org">ok</a><a href="https://example.org">external</a>'
        f'<a href="{REPO}README.md">ok</a><a href="/fraudsimulator/a/">ok</a>'
        '<a href="missing/">bad</a><a href="a/#nowhere">bad</a>'
        f'<a href="{REPO}no/such/file.md">bad</a><a href="/elsewhere/">bad</a>'
    )
    problems, external = check_links.check(tmp_path)
    assert external == 1
    assert len(problems) == 4, problems
    assert any("missing/" in p for p in problems)
    assert any("anchor" in p for p in problems)
    assert any("no/such/file.md" in p for p in problems)
    assert any("/elsewhere/" in p for p in problems)


def test_the_link_check_reports_a_failed_build(tmp_path, monkeypatch, capsys):
    class Failed:
        returncode, stdout, stderr = 1, "", "boom"

    monkeypatch.setattr(check_links, "build", lambda out, repo=check_links.ROOT: Failed())
    assert check_links.main([]) == 1
    assert "failed" in capsys.readouterr().err


def test_every_required_page_is_in_the_nav():
    cfg = yaml.safe_load((ROOT / "mkdocs.yml").read_text())
    nav = {next(iter(item.values())) for item in cfg["nav"]}
    assert set(launch_gate.SITE_PAGES) <= nav
    assert cfg["docs_dir"] == "site" and cfg["strict"] is True
    assert check_links.base_path() == "/fraudsimulator/"


def test_site_numbers_are_traced_like_the_readme():
    scanned = {p.relative_to(ROOT).as_posix() for p in gen_readme._scan_files(ROOT)}
    assert {f"site/{p}" for p in launch_gate.SITE_PAGES} <= scanned
    assert set(launch_gate.CAREER_DOCS) <= scanned
    assert [
        p for p in gen_readme.untraceable(ROOT) if p.startswith(("site/", "docs/launch/"))
    ] == []


def test_an_untraceable_number_on_a_site_page_is_flagged(tmp_path):
    (tmp_path / "site").mkdir()
    (tmp_path / "site" / "page.md").write_text("The rate was 0.1234 and 12.5% of cases.\n")
    problems = gen_readme.untraceable(tmp_path)
    assert len(problems) == 2 and all(p.startswith("site/page.md:1") for p in problems)


def test_the_results_page_is_rendered_from_every_results_file():
    page = gen_site.render_page(ROOT)
    envelopes = gen_site.envelopes(ROOT)
    assert len(envelopes) >= 20
    for rel, env in envelopes:
        assert f"## `{rel}`" in page
        assert env["provenance"]["git_sha"][:10] in page
    assert "volatile" in page
    marker_page = (ROOT / "site" / "results.md").read_text()
    assert gen_site.MARKER in marker_page
    rendered = site_hooks.on_page_markdown(marker_page, page=None)
    assert gen_site.MARKER not in rendered
    assert "results/serving/m7_incident.json" in rendered
    assert site_hooks.on_page_markdown("plain", page=None) == "plain"


def test_the_results_page_formats_values_and_survives_an_empty_results_dir(tmp_path):
    assert gen_site.render_page(tmp_path / "nothing") == "No results files yet."
    assert gen_site.fmt(True) == "true" and gen_site.fmt(1234) == "1,234"
    assert gen_site.fmt(0.5) == "0.5000" and gen_site.fmt([1, 2]) == "list of 2"
    assert gen_site.fmt("a|b") == "a\\|b"
    rows = gen_site.rows("m", {"value": {"a": 1, "b": {"c": 2}}, "volatile": True})
    assert rows == ["| `m` | nested, see the file | | | volatile |"]
    src = ROOT / "results" / "serving" / "m7_serving.json"
    (tmp_path / "results" / "x").mkdir(parents=True)
    shutil.copy(src, tmp_path / "results" / "x" / "ok.json")
    (tmp_path / "results" / "x" / "broken.json").write_text("{")
    (tmp_path / "results" / "x" / "manifest.json").write_text(json.dumps({"files": []}))
    assert [rel for rel, _ in gen_site.envelopes(tmp_path)] == ["results/x/ok.json"]
    out = tmp_path / "page.md"
    assert gen_site.main(["--root", str(tmp_path), "--out", str(out)]) == 0
    assert "results/x/ok.json" in out.read_text()


def test_the_results_page_cli_prints(capsys):
    assert gen_site.main([]) == 0
    assert "results/serving/m7_serving.json" in capsys.readouterr().out
