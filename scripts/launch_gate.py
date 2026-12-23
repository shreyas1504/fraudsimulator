#!/usr/bin/env python3
"""Launch go/no-go: is this checkout fit to be tagged and announced?

    python scripts/launch_gate.py --launch 1 [--json OUT] [--full]

Fast checks (seconds, run on every gate):
  tasks-done        every launch task except the gate itself is `done` with a passing gate record
  board-current     .agents/board.json and the task cards match scripts/board_spec.py
  doctor            no paid service, secret or non-free dependency is required (scripts/doctor.py)
  readme-numbers    the README table is current and no result-like number is untraceable
  results-valid     every results file validates, with its pre-registration committed first
  preregistrations  each of the launch's pre-registrations is well formed, its Result links existing
                    results files and states `Overall: met | partly met | missed`
  adrs              the decision records for the launch exist and use the template
  release-notes     docs/launch/launch<N>.md and CHANGELOG.md exist, and the notes name every
                    pre-registered threshold that was missed (`<results file>: <key>`)
  site              from launch 4: the write-up pages, resume bullets and video script exist, and
                    `mkdocs build --strict` plus the offline link check pass (scripts/check_links.py)

`--full` additionally runs the whole test suite and `make doctor reproduce` in a clean environment
(no keys, no tokens), the way CI does. It takes a long time, so the task gate does not use it; run
it once before tagging.

Exit code 0 = GO, 1 = NO-GO.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
RESULT_LINK = re.compile(r"results/[\w/.\-]+?\.json(?![\w])")
VERDICT = re.compile(r"Overall:\s*(met|partly met|missed)\b", re.I)
ADR_IDS = {
    1: ("000", "001", "002", "021", "022", "023", "024", "025", "026", "027", "028"),
    2: ("011", "012", "013", "014", "015", "016", "017", "018"),
    3: ("003", "004", "005", "006", "007", "008", "009", "010"),
    4: ("019", "020"),
}
THRESHOLD_KEYS = ("preregistered_thresholds_met", "preregistered_criteria")
SITE_FROM_LAUNCH = 4
SITE_PAGES = (
    "index.md",
    "results.md",
    "postmortem-unit-change.md",
    "model-card.md",
    "datasheet.md",
    "threat-model.md",
    "lab-notebook.md",
    "glossary.md",
    "reproduce.md",
)
CAREER_DOCS = ("docs/launch/resume-bullets.md", "docs/launch/video-script.md")


def clean_env() -> dict[str, str]:
    """What a fresh shell has: no keys, no tokens (the CI reproduce job's `env -i`)."""
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "PY", "SSL_CERT_FILE", "VIRTUAL_ENV")
    env = {k: v for k in keep if (v := os.environ.get(k))}
    env.setdefault("PATH", "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin")
    env.setdefault("LANG", "C.UTF-8")
    return env


def run(root: Path, *argv: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(
        [*argv],
        cwd=root,
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def script(root: Path, name: str, *args: str, timeout: int = 900) -> list[str]:
    r = run(root, sys.executable, f"scripts/{name}", *args, timeout=timeout)
    if r.returncode == 0:
        return []
    out = (r.stdout + r.stderr).strip().splitlines()
    return [f"scripts/{name} exited {r.returncode}", *[ln for ln in out if ln.strip()][-12:]]


def load(path: Path) -> Any:
    return json.loads(path.read_text())


# ---------------------------------------------------------------------------------- checks
def launch_tasks(root: Path, launch: int) -> list[dict[str, Any]]:
    board = load(root / ".agents" / "board.json")
    gate = f"launch{launch}-gate"
    return [t for t in board["tasks"] if t["launch"] == launch and t["id"] != gate]


def check_tasks_done(root: Path, launch: int) -> list[str]:
    problems = []
    for t in launch_tasks(root, launch):
        tid = t["id"]
        status = root / ".agents" / "status" / f"{tid}.json"
        if not status.is_file() or load(status).get("status") != "done":
            problems.append(f"{tid}: not done")
            continue
        rec = root / "results" / "gates" / f"{tid}.json"
        if not rec.is_file():
            problems.append(f"{tid}: no gate record (results/gates/{tid}.json)")
        elif not load(rec).get("passed"):
            problems.append(f"{tid}: its gate record says it did not pass")
    return problems


def check_board(root: Path, _launch: int) -> list[str]:
    return script(root, "build_board.py", "--check")


def check_doctor(root: Path, _launch: int) -> list[str]:
    return script(root, "doctor.py")


def check_readme(root: Path, _launch: int) -> list[str]:
    return script(root, "gen_readme.py", "--check")


def results_files(root: Path) -> list[str]:
    out = []
    for p in sorted((root / "results").rglob("*.json")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith("results/gates/"):
            continue
        try:
            doc = load(p)
        except ValueError:
            out.append(rel)  # unreadable: let check_results report it
            continue
        if isinstance(doc, dict) and "schema_version" in doc:  # envelopes only, not manifests
            out.append(rel)
    return out


def check_results(root: Path, _launch: int) -> list[str]:
    files = results_files(root)
    return script(root, "check_results.py", *files) if files else ["no results files at all"]


def prereg_ids(root: Path, launch: int) -> list[str]:
    return [
        t["id"].removeprefix("prereg-")
        for t in launch_tasks(root, launch)
        if t["id"].startswith("prereg-")
    ]


def result_section(text: str) -> str:
    m = re.search(r"^##\s+Result\b(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else ""


def check_preregistrations(root: Path, launch: int) -> list[str]:
    problems: list[str] = []
    for pid in prereg_ids(root, launch):
        rel = f"docs/preregistration/{pid}.md"
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: missing")
            continue
        problems += script(root, "check_prereg.py", rel)
        res = result_section(path.read_text())
        if "pending" in res.lower():
            problems.append(f"{rel}: the Result section is still pending")
            continue
        links = RESULT_LINK.findall(res)
        if not links:
            problems.append(f"{rel}: the Result section links no results file")
        problems += [
            f"{rel}: Result links {ln}, which does not exist"
            for ln in links
            if not (root / ln).is_file()
        ]
        if not VERDICT.search(res):
            problems.append(
                f"{rel}: the Result section has no 'Overall: met | partly met | missed' line"
            )
    return problems


def check_adrs(root: Path, launch: int) -> list[str]:
    problems = []
    d = root / "docs" / "decisions"
    for adr in ADR_IDS.get(launch, ()):
        if not list(d.glob(f"ADR-{adr}-*.md")):
            problems.append(f"docs/decisions/ADR-{adr}-*.md is missing")
    for name in ("TEMPLATE.md", "README.md"):
        if not (d / name).is_file():
            problems.append(f"docs/decisions/{name} is missing")
    return problems


def missed(root: Path, launch: int) -> Iterator[str]:
    """`<results stem>: <key>` for every pre-registered threshold that a results file reports false."""
    seen: set[str] = set()
    for pid in prereg_ids(root, launch):
        path = root / "docs" / "preregistration" / f"{pid}.md"
        if not path.is_file():
            continue
        for link in RESULT_LINK.findall(result_section(path.read_text())):
            f = root / link
            if link in seen or not f.is_file():
                continue
            seen.add(link)
            try:
                metrics = load(f)["metrics"]
            except (ValueError, KeyError):
                continue
            for key in sorted(metrics):
                if key not in THRESHOLD_KEYS and not key.endswith("_met"):
                    continue
                value = (metrics.get(key) or {}).get("value")
                if isinstance(value, dict):
                    yield from (f"{f.stem}: {k}" for k in _false_keys(value))
                elif value is False:
                    yield f"{f.stem}: {key}"


def _false_keys(d: dict[str, Any], prefix: str = "") -> Iterator[str]:
    for k, v in d.items():
        if v is False:
            yield f"{prefix}{k}"
        elif isinstance(v, dict):
            yield from _false_keys(v, f"{prefix}{k}.")


def check_release_notes(root: Path, launch: int) -> list[str]:
    problems = []
    notes = root / "docs" / "launch" / f"launch{launch}.md"
    if not notes.is_file():
        problems.append(f"docs/launch/launch{launch}.md is missing")
    else:
        text = notes.read_text()
        for m in sorted(set(missed(root, launch))):
            if f"`{m}`" not in text:
                problems.append(
                    f"docs/launch/launch{launch}.md does not mention the missed threshold `{m}`"
                )
    log = root / "CHANGELOG.md"
    if not log.is_file() or f"## [{launch}.0.0]" not in log.read_text():
        problems.append(f"CHANGELOG.md has no '## [{launch}.0.0]' entry")
    return problems


def check_site(root: Path, launch: int) -> list[str]:
    """From launch 4: every write-up page exists, `mkdocs build --strict` passes and every link resolves."""
    if launch < SITE_FROM_LAUNCH:
        return []
    problems = [f"site/{p} is missing" for p in SITE_PAGES if not (root / "site" / p).is_file()]
    problems += [f"{p} is missing" for p in CAREER_DOCS if not (root / p).is_file()]
    if not (root / "mkdocs.yml").is_file():
        return [*problems, "mkdocs.yml is missing"]
    return problems + script(root, "check_links.py")


CHECKS: list[tuple[str, Callable[[Path, int], list[str]]]] = [
    ("tasks-done", check_tasks_done),
    ("board-current", check_board),
    ("doctor", check_doctor),
    ("readme-numbers", check_readme),
    ("results-valid", check_results),
    ("preregistrations", check_preregistrations),
    ("adrs", check_adrs),
    ("release-notes", check_release_notes),
    ("site", check_site),
]


def check_full(root: Path, _launch: int) -> list[str]:
    """The whole test suite, then `make doctor reproduce` in a clean environment."""
    problems = []
    t = run(root, sys.executable, "-m", "pytest", "-q", "-x", "-W", "ignore", timeout=7200)
    if t.returncode != 0:
        problems += ["the full test suite failed", *t.stdout.strip().splitlines()[-15:]]
    r = run(root, "make", "doctor", "reproduce", timeout=7200)
    if r.returncode != 0:
        problems += [
            "`make doctor reproduce` failed with an empty environment",
            *r.stdout.strip().splitlines()[-15:],
            *r.stderr.strip().splitlines()[-10:],
        ]
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--launch", type=int, required=True)
    ap.add_argument("--root", type=Path, default=HERE)
    ap.add_argument("--json", type=Path, help="write the report here")
    ap.add_argument("--full", action="store_true", help="also run all tests and `make reproduce`")
    args = ap.parse_args(argv)

    checks = list(CHECKS) + ([("full-suite-and-reproduce", check_full)] if args.full else [])
    report = []
    for name, fn in checks:
        problems = fn(args.root, args.launch)
        report.append({"name": name, "ok": not problems, "problems": problems})
        print(f"[{'ok  ' if not problems else 'FAIL'}] {name}")
        for p in problems:
            print(f"        - {p}")
    go = all(c["ok"] for c in report)
    print(f"launch {args.launch}: {'GO' if go else 'NO-GO'}")
    if args.json:
        args.json.write_text(
            json.dumps({"launch": args.launch, "go": go, "checks": report}, indent=2)
        )
    return 0 if go else 1


if __name__ == "__main__":
    raise SystemExit(main())
