#!/usr/bin/env python3
"""Check a pre-registration file has every required section and a numeric success threshold.

Usage: check_prereg.py docs/preregistration/<task>.md [...]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REQUIRED_SECTIONS = [
    "Question",
    "Hypothesis",
    "Metrics",
    "Success threshold",
    "Data and split",
    "Method",
    "Baselines",
    "What would count as a miss",
    "Limitations",
    "Result",
]


AMENDMENT_FIELDS = [
    "Authorised by",
    "Reason",
    "Results seen before this amendment",
    "Changes",
    "Unchanged",
]
AMENDMENT_HEAD = re.compile(r"^###\s+A\d+:.*\((\d{4}-\d{2}-\d{2})\)\s*$", re.M)


def check_amendments(path: Path, text: str) -> list[str]:
    """A pre-registration is never edited after results exist, but it may be amended in a dated entry
    appended after ``## Result`` that says who allowed it, why, what had been seen, and what changed."""
    sec = re.search(r"^##\s+Amendments\b(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    if not sec:
        return []
    problems = []
    res = re.search(r"^##\s+Result\b", text, re.M | re.I)
    if not res or res.start() > sec.start():
        problems.append(f"{path}: '## Amendments' must come after '## Result'")
    body = sec.group(1)
    heads = list(re.finditer(r"^###\s+A\d+.*$", body, re.M))
    if not heads:
        problems.append(f"{path}: '## Amendments' has no '### A<n>: <title> (YYYY-MM-DD)' entry")
    for i, h in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
        entry = body[h.start() : end]
        if not AMENDMENT_HEAD.match(h.group(0)):
            problems.append(
                f"{path}: amendment '{h.group(0).strip()}' needs a date (YYYY-MM-DD) in its heading"
            )
        for field in AMENDMENT_FIELDS:
            if not re.search(rf"^-\s+{re.escape(field)}:\s*\S", entry, re.M):
                problems.append(f"{path}: amendment '{h.group(0).strip()}' is missing '- {field}:'")
    return problems


def check(path: Path) -> list[str]:
    if not path.exists():
        return [f"{path}: missing"]
    text = path.read_text()
    problems = []
    if not re.search(r"^Status:\s*pre-registered", text, re.M | re.I):
        problems.append(f"{path}: needs a 'Status: pre-registered' line")
    for sec in REQUIRED_SECTIONS:
        if not re.search(rf"^##\s+{re.escape(sec)}\b", text, re.M | re.I):
            problems.append(f"{path}: missing section '## {sec}'")
    m = re.search(r"^##\s+Success threshold\b(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    if m and not re.search(r"\d", m.group(1)):
        problems.append(f"{path}: 'Success threshold' must contain a number")
    r = re.search(r"^##\s+Result\b(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    if r and "pending" not in r.group(1).lower() and "results/" not in r.group(1).lower():
        problems.append(
            f"{path}: 'Result' must say pending (before the run) or link results/*.json"
        )
    problems += check_amendments(path, text)
    return problems


def main(argv: list[str]) -> int:
    problems = [p for f in argv for p in check(Path(f))]
    for p in problems:
        print(f"check_prereg: {p}", file=sys.stderr)
    return 1 if problems or not argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
