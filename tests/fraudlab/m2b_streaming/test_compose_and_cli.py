"""docker-compose.lab.yml passes `make doctor`; the CLI runs the pipeline on the in-memory broker."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_compose_file_uses_free_pinned_images_and_doctor_passes():
    text = (ROOT / "docker-compose.lab.yml").read_text()
    images = re.findall(r"^\s*image:\s*(\S+)", text, re.M)
    assert any(i.startswith("apache/kafka:") for i in images)
    assert any(i.startswith(("redis:7.", "valkey/valkey:")) for i in images)
    assert not any("redpanda" in i for i in images)
    r = subprocess.run(
        [sys.executable, "scripts/doctor.py"], cwd=ROOT, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_cli_demo_runs_end_to_end_in_memory(tmp_path):
    from streaming.__main__ import main

    rc = main(
        [
            "demo",
            "--memory",
            "--bronze",
            str(tmp_path / "bronze"),
            "--set",
            "days=1",
            "--set",
            "entities.n_customers=150",
        ]
    )
    assert rc == 0
    assert any((tmp_path / "bronze").rglob("*.parquet"))
