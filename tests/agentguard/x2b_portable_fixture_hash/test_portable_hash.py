"""x2b-portable-fixture-hash: fixture hashes must not depend on the zlib build.

The v2 fixture manifest used to pin only the sha256 of the .gz bytes, which differ between zlib
builds (GitHub's Linux runners regenerated 67de9b70 against the committed 8dde69da). The portable
check is ``content_sha256``, the sha256 of the decompressed JSONL. The old ``sha256`` stays as the
record of the committed file as built. A different gzip implementation is simulated by forcing
another compresslevel.
"""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / "tests" / "agentguard" / "fixtures" / "intent_v2"
X2_FIX = ROOT / "tests" / "agentguard" / "x2_firewall" / "fixtures"
RESULTS = ROOT / "results" / "agentguard" / "x2b_intent_v2.json"

# The committed .gz as built (unchanged by this task) and its decompressed content.
BUILT_SHA256 = "8dde69daed709b438aa8d01809b8de63d25eb83e1135b11fb2af99a81301c700"
CONTENT_SHA256 = "21446a78766fbaffba0c50adc312bd93ce9243d64d721caa470c8741d322e4b8"
# X2's frozen v1 fixtures: decompressed content must stay byte-for-byte the same.
V1_CONTENT = {
    "planted.jsonl.gz": "873937d8bcde2d483bbffde3ea78b84c2fd2bfa26c9363363583a42be6b72631",
    "benign.jsonl.gz": "4348a3a1e535e14377ec1f1d9d9782392986c8af329d66d2d6c354901868434b",
}


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@pytest.fixture
def other_zlib(monkeypatch):
    """Stand in for a different gzip/zlib build: same content, different compressed bytes."""
    orig = gzip.compress

    def compress(data, compresslevel=9, *, mtime=None):
        return orig(data, compresslevel=1, mtime=mtime)

    monkeypatch.setattr(gzip, "compress", compress)
    return orig


def test_manifest_gains_content_sha256_and_keeps_the_build_record():
    man = json.loads((FIX / "MANIFEST.json").read_text())
    blob = (FIX / man["file"]).read_bytes()
    assert man["sha256"] == BUILT_SHA256 == _sha(blob)  # the committed file, unchanged
    assert man["content_sha256"] == CONTENT_SHA256 == _sha(gzip.decompress(blob))


def test_another_gzip_build_changes_the_bytes_but_not_content_sha256(other_zlib):
    g = _load("x2fv2_port", "experiments/x2_fixtures_v2.py")
    blob = g.build()
    assert _sha(blob) != BUILT_SHA256  # the failure mode CI hit: different .gz bytes
    man = g.manifest_for(blob)
    assert man["content_sha256"] == CONTENT_SHA256
    on_disk = json.loads((FIX / "MANIFEST.json").read_text())
    assert g.portable(man) == g.portable(on_disk)


def test_generator_check_passes_under_another_gzip_build(other_zlib):
    g = _load("x2fv2_check", "experiments/x2_fixtures_v2.py")
    assert g.main(["--check"]) == 0


def test_existing_fixture_test_passes_under_another_gzip_build(other_zlib):
    t = _load("x2b_fixture_test", "tests/agentguard/x2b_intent_v2/test_fixture_v2.py")
    t.test_generator_is_deterministic_and_reproduces_the_manifest()
    t.test_manifest_hash_seed_and_count_match_the_fixture()


def test_experiment_checks_content_not_gzip_bytes(tmp_path, monkeypatch):
    x = _load("x2b_exp_port", "experiments/x2b_intent_v2.py")
    d = tmp_path / "intent_v2"
    d.mkdir()
    shutil.copy(FIX / "MANIFEST.json", d / "MANIFEST.json")
    content = gzip.decompress((FIX / "benign_v2.jsonl.gz").read_bytes())
    (d / "benign_v2.jsonl.gz").write_bytes(gzip.compress(content, compresslevel=1, mtime=0))
    monkeypatch.setattr(x, "V2_DIR", d)
    rows, man = x.v2_rows()  # re-compressed bytes are accepted
    assert len(rows) == man["count"] == 5000

    tampered = content.replace(b'"benign-v2-00000"', b'"benign-v2-99999"', 1)
    assert tampered != content
    (d / "benign_v2.jsonl.gz").write_bytes(gzip.compress(tampered, mtime=0))
    with pytest.raises(SystemExit, match="content_sha256"):
        x.v2_rows()  # changed content is still refused


def test_v1_fixture_contents_are_unchanged():
    for name, want in V1_CONTENT.items():
        assert _sha(gzip.decompress((X2_FIX / name).read_bytes())) == want, name


def test_results_still_record_the_built_fixture_hash():
    m = json.loads(RESULTS.read_text())["metrics"]
    assert m["v2_fixture_sha256"]["value"] == BUILT_SHA256
