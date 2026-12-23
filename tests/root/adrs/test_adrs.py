"""Architecture decision records: one template, every evidence link resolves to a real file/key."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
DECISIONS = ROOT / "docs" / "decisions"
IDS = ["000", "001", "002", "021", "022", "023", "024", "025", "026", "027", "028"]
IDS += ["011", "012", "013", "014", "015", "016", "017", "018"]
IDS += ["003", "004", "005", "006", "007", "008", "009", "010"]
IDS += ["019", "020"]
SECTIONS = [
    "## Context",
    "## Options considered",
    "## Decision",
    "## Why not the others",
    "## Evidence",
    "## Consequences",
    "## Revisit when",
]
STATUSES = ("accepted", "proposed", "superseded")
RESULT_REF = re.compile(r"results/[\w/.\-]+?\.json(?![\w])(?:#[\w.\[\]]+)?")
METRIC_KEY = re.compile(r"metrics(?:\.[\w]+|\[\d+\])+")
EVIDENCE_ROOTS = (
    "results/",
    "docs/preregistration/",
    "tests/",
    "agentguard/",
    "fraudlab/",
    "contracts/",
    "scripts/",
    "app/",
    "docs/",
    "configs/",
    "experiments/",
)
LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")


def adr_files() -> dict[str, Path]:
    out = {}
    for i in IDS:
        found = sorted(DECISIONS.glob(f"ADR-{i}-*.md"))
        out[i] = found[0] if found else DECISIONS / f"ADR-{i}-MISSING.md"
    return out


FILES = adr_files()


def section(text: str, heading: str) -> str:
    start = text.index(heading) + len(heading)
    end = text.find("\n## ", start)
    return text[start : end if end != -1 else len(text)]


def resolve(doc: object, path: str) -> object:
    cur = doc
    for part in re.findall(r"[^.\[\]]+|\[\d+\]", path):
        cur = cur[int(part[1:-1])] if part.startswith("[") else cur[part]
    return cur


def test_template_and_index_exist():
    template = (DECISIONS / "TEMPLATE.md").read_text()
    for heading in SECTIONS:
        assert heading in template, heading
    assert "- Status:" in template
    index = (DECISIONS / "README.md").read_text()
    for i, path in FILES.items():
        assert path.name in index, f"ADR-{i} is not in the index"


@pytest.mark.parametrize("adr", IDS)
def test_adr_exists_and_uses_the_template(adr):
    path = FILES[adr]
    assert path.is_file(), f"ADR-{adr} is missing"
    text = path.read_text()
    assert text.startswith(f"# ADR-{adr}: "), "the title must be '# ADR-NNN: ...'"
    m = re.search(r"^- Status: (\w+)", text, re.M)
    assert m and m.group(1) in STATUSES, "needs '- Status: accepted|proposed|superseded'"
    positions = [text.find(h) for h in SECTIONS]
    assert all(p >= 0 for p in positions), [
        h for h, p in zip(SECTIONS, positions, strict=True) if p < 0
    ]
    assert positions == sorted(positions), "sections are out of order"
    for heading in SECTIONS:
        assert section(text, heading).strip(), f"{heading} is empty"


@pytest.mark.parametrize("adr", IDS)
def test_options_decision_and_revisit_are_substantive(adr):
    text = FILES[adr].read_text()
    options = section(text, "## Options considered")
    assert len(re.findall(r"^\s*(?:[-*]|\d+\.)\s", options, re.M)) >= 2, "list at least two options"
    assert (
        "revisit" in section(text, "## Revisit when").lower()
        or len(section(text, "## Revisit when").split()) >= 8
    )


@pytest.mark.parametrize("adr", IDS)
def test_evidence_links_resolve_to_existing_files_and_keys(adr):
    text = FILES[adr].read_text()
    evidence = section(text, "## Evidence")
    refs = RESULT_REF.findall(text)
    # evidence names at least one real artefact
    paths = re.findall(r"`([\w./\-]+\.\w+)(?:#[^`]*)?`|\]\(([\w./\-]+)(?:#[^)]*)?\)", evidence)
    named = [a or b for a, b in paths if (a or b).startswith(EVIDENCE_ROOTS)]
    assert named, "the Evidence section must cite at least one file in the repository"
    for p in named:
        assert (ROOT / p).exists() or (FILES[adr].parent / p).exists(), f"{p} does not exist"
    for ref in refs:
        path, _, frag = ref.partition("#")
        f = ROOT / path
        assert f.is_file(), f"{path} does not exist"
        if frag:
            assert resolve(json.loads(f.read_text()), frag) is not None, f"{ref} does not resolve"


@pytest.mark.parametrize("adr", IDS)
def test_relative_markdown_links_resolve(adr):
    path = FILES[adr]
    for target in LINK.findall(path.read_text()):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        assert (path.parent / target).exists() or (ROOT / target).exists(), target


def test_every_adr_number_is_unique_and_filenames_follow_the_pattern():
    names = [p.name for p in DECISIONS.glob("ADR-*.md")]
    numbers = [n.split("-")[1] for n in names]
    assert len(numbers) == len(set(numbers))
    for n in names:
        assert re.fullmatch(r"ADR-\d{3}-[a-z0-9\-]+\.md", n), n


def test_claims_that_quote_a_result_name_the_file_it_came_from():
    """An ADR that states a measured number must say which results file it is read from."""
    for adr, path in FILES.items():
        text = path.read_text()
        if re.search(r"\b0\.\d{3,4}\b", text):
            assert "results/" in text, f"ADR-{adr} quotes a number without citing a results file"


def _cited_results(text: str) -> list[dict]:
    files = {ref.partition("#")[0] for ref in RESULT_REF.findall(text)}
    return [json.loads((ROOT / f).read_text()) for f in sorted(files) if (ROOT / f).is_file()]


@pytest.mark.parametrize("adr", IDS)
def test_every_metrics_key_an_adr_names_exists_in_a_results_file_it_cites(adr):
    text = FILES[adr].read_text()
    docs = _cited_results(text)
    for key in sorted(set(METRIC_KEY.findall(text))):
        found = False
        for d in docs:
            try:
                resolve(d, key)
                found = True
                break
            except (KeyError, IndexError, TypeError):
                continue
        assert found, f"ADR-{adr}: {key} is not a key of any results file it cites"
