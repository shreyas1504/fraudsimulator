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
    return problems


def main(argv: list[str]) -> int:
    problems = [p for f in argv for p in check(Path(f))]
    for p in problems:
        print(f"check_prereg: {p}", file=sys.stderr)
    return 1 if problems or not argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
