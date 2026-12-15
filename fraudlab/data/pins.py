"""Check a licence-restricted input file against the sha256 pinned in data/manifest.json (D-3)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def file_sha256(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_pin(path: str | Path, name: str, manifest_path: str | Path) -> dict[str, Any]:
    """The pin record of ``path``; refuses an unpinned file or one that differs from its pin."""
    entry = json.loads(Path(manifest_path).read_text())["datasets"][name]
    pin = entry.get("sha256")
    if not pin:
        raise ValueError(
            f"{name} is not pinned in data/manifest.json: run download_data.py pin {name}"
        )
    if file_sha256(path) != pin:
        raise ValueError(
            f"{Path(path).name} does not match the sha256 pinned in data/manifest.json; "
            "re-download it (experiments never run on an unpinned file)"
        )
    return {
        "name": name,
        "path": entry.get("file", Path(path).name),
        "sha256": pin,
        "matches_manifest": True,
    }
