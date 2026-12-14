"""M0 gate: pyproject extras, Makefile, lint config, CI, data script, doctor, plan copy."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
PLAN_SRC = Path.home() / ".cursor" / "plans" / "fraudsimulator_live_upgrade_fafbc2fd.plan.md"

# Every library the plan needs, by extras group (normalized names).
REQUIRED_EXTRAS = {
    "product": {
        "cryptography",
        "pyyaml",
        "jsonschema",
        "numpy",
        "pandas",
        "scikit-learn",
        "redis",
        "fakeredis",
    },
    "lab": {
        "numpy",
        "pandas",
        "scipy",
        "scikit-learn",
        "xgboost",
        "lightgbm",
        "duckdb",
        "pyarrow",
        "pandera",
        "dbt-duckdb",
        "dagster",
        "dagster-webserver",
        "dagster-dbt",
        "confluent-kafka",
        "redis",
        "fakeredis",
        "shap",
        "statsmodels",
        "networkx",
        "matplotlib",
        "seaborn",
        "testcontainers",
        "pyyaml",
    },
    "app": {
        "streamlit",
        "plotly",
        "matplotlib",
        "seaborn",
        "fastapi",
        "uvicorn",
        "httpx",
        "pyvis",
        "networkx",
    },
    "dev": {
        "pytest",
        "pytest-cov",
        "hypothesis",
        "ruff",
        "pre-commit",
        "jsonschema",
        "pyyaml",
        "mkdocs",
        "mkdocs-material",
    },
}


def normalize(spec: str) -> str:
    name = spec
    for ch in "[<>=!~; ":
        name = name.split(ch)[0]
    return name.lower().replace("_", "-")


@pytest.fixture(scope="module")
def pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())


@pytest.mark.parametrize("group", sorted(REQUIRED_EXTRAS))
def test_extras_group_lists_every_planned_library(pyproject, group):
    extras = pyproject["project"]["optional-dependencies"]
    assert group in extras
    have = {normalize(s) for s in extras[group]}
    missing = REQUIRED_EXTRAS[group] - have
    assert not missing, f"extras[{group}] is missing {sorted(missing)}"


def test_catboost_is_cut(pyproject):
    everything = json.dumps(pyproject["project"]["optional-dependencies"]).lower()
    assert "catboost" not in everything


def test_every_dependency_has_a_version_bound(pyproject):
    for group, specs in pyproject["project"]["optional-dependencies"].items():
        if group == "all":
            continue
        for spec in specs:
            assert any(op in spec for op in (">=", "==", "~=")), f"{group}: {spec} unbounded"


def test_packages_declared(pyproject):
    find = pyproject["tool"]["setuptools"]["packages"]["find"]
    for pkg in ("agentguard*", "fraudlab*", "contracts*"):
        assert pkg in find["include"]


def test_makefile_has_required_targets():
    mk = (ROOT / "Makefile").read_text()
    for target in ["test:", "lint:", "gate:", "reproduce:", "doctor:", "setup:"]:
        assert any(line.startswith(target) for line in mk.splitlines()), target
    assert "include mk/product.mk" in mk and "include mk/lab.mk" in mk


def test_make_gate_requires_task():
    # When this test runs inside `make gate TASK=...`, MAKEFLAGS carries TASK=... into the child
    # make and would recurse forever. Scrub make's inherited state.
    env = {
        k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "TASK")
    }
    out = subprocess.run(["make", "gate"], cwd=ROOT, capture_output=True, text=True, env=env)
    assert out.returncode != 0
    assert "TASK" in out.stderr + out.stdout


def test_ruff_and_pytest_configured(pyproject):
    assert "ruff" in pyproject["tool"]
    assert pyproject["tool"]["ruff"]["line-length"] >= 88
    assert "pytest" in pyproject["tool"]
    assert pyproject["tool"]["coverage"]["report"]["fail_under"] >= 0


def test_precommit_has_ruff_and_ownership_hooks():
    cfg = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    ids = {h["id"] for repo in cfg["repos"] for h in repo["hooks"]}
    assert {"ruff-check", "ruff-format", "check-ownership"} <= ids


def test_ci_workflow_structure():
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    # pending install: see scripts/install_ci.sh (needs `workflow` token scope)
    if not ci_path.exists():
        ci_path = ROOT / "ci" / "ci.yml"
    wf = yaml.safe_load(ci_path.read_text())
    jobs = wf["jobs"]
    assert {"lint-test", "doctor-reproduce", "ownership", "gate"} <= set(jobs)
    # the free-infra guard job must run with no secrets
    text = ci_path.read_text()
    assert "secrets." not in text.replace("secrets.GITHUB_TOKEN", "")
    assert "env -i" in text, "reproduce must run in a scrubbed environment"


def test_plan_copied_to_docs():
    copy = ROOT / "docs" / "PLAN.md"
    assert copy.exists()
    if PLAN_SRC.exists():
        assert copy.read_bytes() == PLAN_SRC.read_bytes()


# ---------------------------------------------------------------- download_data


def load_dl():
    from scripts import download_data

    return download_data


def test_sha256_and_verify_ok(tmp_path):
    dl = load_dl()
    f = tmp_path / "x.csv"
    f.write_text("a,b\n1,2\n3,4\n")
    expected = hashlib.sha256(f.read_bytes()).hexdigest()
    res = dl.verify_file(f, sha256=expected, size_bytes=f.stat().st_size, rows=2)
    assert res.status == "ok"


def test_verify_detects_tampering_and_missing(tmp_path):
    dl = load_dl()
    f = tmp_path / "x.csv"
    f.write_text("a,b\n1,2\n")
    good = hashlib.sha256(f.read_bytes()).hexdigest()
    f.write_text("a,b\n1,3\n")
    assert dl.verify_file(f, sha256=good).status == "mismatch"
    assert dl.verify_file(tmp_path / "nope.csv", sha256=good).status == "missing"
    # row-count or size mismatch is caught even when unpinned
    assert dl.verify_file(f, sha256=None, rows=99).status == "mismatch"
    assert dl.verify_file(f, sha256=None).status == "unpinned"


def test_cli_verify_and_pin(tmp_path):
    manifest = tmp_path / "manifest.json"
    data = tmp_path / "d.csv"
    data.write_text("h\n1\n2\n")
    manifest.write_text(
        json.dumps(
            {
                "datasets": {
                    "toy": {"file": str(data), "sha256": None, "rows": 2, "size_bytes": None}
                }
            }
        )
    )
    run = lambda *a: subprocess.run(  # noqa: E731
        [
            sys.executable,
            str(ROOT / "scripts" / "download_data.py"),
            "--manifest",
            str(manifest),
            *a,
        ],
        capture_output=True,
        text=True,
    )
    assert run("verify", "toy").returncode == 0  # unpinned: size/rows ok, warns
    assert run("pin", "toy").returncode == 0
    pinned = json.loads(manifest.read_text())["datasets"]["toy"]["sha256"]
    assert pinned == hashlib.sha256(data.read_bytes()).hexdigest()
    assert run("verify", "toy").returncode == 0
    data.write_text("h\n1\n9\n")
    assert run("verify", "toy").returncode == 1


def test_real_manifest_lists_both_datasets_and_needs_no_credentials():
    m = json.loads((ROOT / "data" / "manifest.json").read_text())["datasets"]
    assert {"ulb", "paysim"} <= set(m)
    assert m["ulb"]["rows"] == 284807
    assert m["paysim"]["rows"] == 6362620
    blob = json.dumps(m).lower()
    assert "api_key" not in blob and "token" not in blob


# ---------------------------------------------------------------- doctor


def load_doctor():
    from scripts import doctor

    return doctor


def write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def minimal_pyproject(deps: list[str]) -> str:
    items = ", ".join(f'"{d}"' for d in deps)
    return f'[project]\nname="x"\nversion="0"\n[project.optional-dependencies]\nproduct=[{items}]\n'


def test_doctor_flags_paid_sdk(tmp_path):
    doctor = load_doctor()
    write(tmp_path, "pyproject.toml", minimal_pyproject(["openai>=1.0", "numpy>=1.0"]))
    problems = doctor.check_dependencies(tmp_path)
    assert any("openai" in p for p in problems)
    write(tmp_path, "pyproject.toml", minimal_pyproject(["numpy>=1.0"]))
    assert doctor.check_dependencies(tmp_path) == []


def test_doctor_flags_secrets(tmp_path):
    doctor = load_doctor()
    fake_key = "AK" + "IA" + "ABCDEFGHIJKLMNOP"  # built at runtime: no literal in repo
    write(tmp_path, "a.py", f'KEY = "{fake_key}"\n')
    write(tmp_path, ".env", "FOO=bar\n")
    problems = doctor.check_secrets(tmp_path)
    assert any("a.py" in p for p in problems)
    assert any(".env" in p for p in problems)


def test_doctor_clean_tree_has_no_secret_findings(tmp_path):
    doctor = load_doctor()
    write(tmp_path, "a.py", "x = 1\n")
    assert doctor.check_secrets(tmp_path) == []


def test_doctor_flags_required_api_key_env(tmp_path):
    doctor = load_doctor()
    write(tmp_path, "agentguard/llm.py", 'import os\nk = os.environ["SOME_API_KEY"]\n')
    assert doctor.check_required_env(tmp_path)
    write(tmp_path, "agentguard/llm.py", 'import os\nk = os.environ.get("SOME_API_KEY")\n')
    assert doctor.check_required_env(tmp_path) == []


@pytest.mark.parametrize(
    "image,ok",
    [
        ("redis:7.2-alpine", True),
        ("valkey/valkey:8", True),
        ("apache/kafka:3.8.0", True),
        ("redis:7.4", False),
        ("redis:latest", False),
        ("redpandadata/redpanda:v24.1", False),
        ("bitnami/kafka:3.7", False),
        ("mystery/thing:1", False),
    ],
)
def test_doctor_docker_image_policy(tmp_path, image, ok):
    doctor = load_doctor()
    write(tmp_path, "docker-compose.lab.yml", f"services:\n  s:\n    image: {image}\n")
    assert (doctor.check_docker_images(tmp_path) == []) is ok


def test_doctor_flags_workflow_secrets_and_paid_runners(tmp_path):
    doctor = load_doctor()
    write(
        tmp_path,
        ".github/workflows/ci.yml",
        "jobs:\n  a:\n    runs-on: ubuntu-latest-xl\n    steps:\n      - run: echo ${{ secrets.OPENAI_KEY }}\n",
    )
    problems = doctor.check_workflows(tmp_path)
    assert len(problems) == 2
    write(
        tmp_path,
        ".github/workflows/ci.yml",
        "jobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ${{ secrets.GITHUB_TOKEN }}\n",
    )
    assert doctor.check_workflows(tmp_path) == []


def test_doctor_license_screen():
    doctor = load_doctor()
    assert doctor.is_non_free_license("Business Source License 1.1")
    assert doctor.is_non_free_license("Server Side Public License")
    assert not doctor.is_non_free_license("Apache Software License")
    assert not doctor.is_non_free_license("MIT")


def test_doctor_passes_on_this_repo():
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "doctor.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stdout + out.stderr
