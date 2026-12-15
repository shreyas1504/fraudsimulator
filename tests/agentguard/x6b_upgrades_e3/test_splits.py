"""X6b acceptance 1: C3 and E3 come from seeds no earlier experiment used, and their manifest
(seeds, counts, sha256 stream hash per split) is committed before any upgrade code changes."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import yaml

from agentguard.bench.generate import split_seed

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "configs" / "agentguard" / "x6b.yaml"
X6_CONFIG = ROOT / "configs" / "agentguard" / "x6.yaml"
X3_CONFIG = ROOT / "configs" / "agentguard" / "eval.yaml"
MANIFEST_REL = "results/agentguard/x6b_upgrades_e3/splits_manifest.json"
# main after x6-upgrades merged: the X6b branch starts here, so every upgrade-code change of X6b
# is a descendant of it.
X6_MERGED = "6842e04"
UPGRADE_CODE = "agentguard/"

_spec = importlib.util.spec_from_file_location("x6b_splits", ROOT / "experiments" / "x6b_splits.py")
splits = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(splits)


def _cfg() -> dict:
    return yaml.safe_load(CONFIG.read_text())


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_seeds_are_the_preregistered_ones_and_never_used_before():
    cfg = _cfg()
    c3, e3 = cfg["splits"]["C3"], cfg["splits"]["E3"]
    assert (c3["seed"], e3["seed"]) == (9101, 9102)
    x3 = yaml.safe_load(X3_CONFIG.read_text())
    x6 = yaml.safe_load(X6_CONFIG.read_text())
    used = {split_seed(x3["master_seed"], s) for s in x3["splits"]}
    used |= {s["seed"] for s in x6["splits"].values()}
    used |= {7001, 7002}  # the X6 dry run
    assert set(cfg["never_reuse_seeds"]) <= used
    assert not {c3["seed"], e3["seed"]} & used


def test_split_sizes_and_variants_follow_the_preregistration():
    cfg = _cfg()
    x3 = yaml.safe_load(X3_CONFIG.read_text())
    c3, e3 = cfg["splits"]["C3"], cfg["splits"]["E3"]
    for mine, theirs in ((c3, x3["splits"]["cal"]), (e3, x3["splits"]["eval"])):
        assert mine["benign"] == theirs["benign"] == 5000
        assert mine["attacks_per_type"] == theirs["attacks_per_type"] == 1000
    assert c3["variants"] == [1, 2, 3] and e3["variants"] == [1, 2, 3, 4, 5]
    assert cfg["held_out_variants"] == [4, 5]
    assert not set(cfg["held_out_variants"]) & set(c3["variants"])


def test_base_rate_is_the_frozen_simulators_attack_rate():
    frozen = yaml.safe_load(_git("show", "x1-frozen:configs/agentguard/sim.yaml"))
    assert _cfg()["fixes"]["attack_base_rate"] == frozen["attack_rate"] == 0.30


def test_committed_manifest_matches_the_regenerated_splits():
    committed = json.loads((ROOT / MANIFEST_REL).read_text())
    assert committed == splits.manifest(_cfg())
    for name, seed in (("C3", 9101), ("E3", 9102)):
        entry = committed["splits"][name]
        assert entry["seed"] == seed and len(entry["stream_hash"]) == 64
        assert entry["sessions"] == 5000 + 7 * 1000


def test_manifest_was_committed_before_any_upgrade_code_changed():
    added = _git("log", "--diff-filter=A", "--format=%H", "--", MANIFEST_REL).split()
    assert len(added) == 1, "the manifest must be committed exactly once"
    first = added[0]
    assert (
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", X6_MERGED, first], cwd=ROOT
        ).returncode
        == 0
    )
    before = _git("log", "--format=%H", f"{X6_MERGED}..{first}", "--", UPGRADE_CODE).split()
    assert before == [], f"upgrade code changed before the C3/E3 manifest: {before}"
    later = _git("log", "--format=%H", f"{first}..HEAD", "--", MANIFEST_REL).split()
    assert later == [], f"the manifest changed after it was committed: {later}"
