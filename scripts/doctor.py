#!/usr/bin/env python3
"""`make doctor`: fail if anything paid, secret or non-free is required.

Checks (all offline, stdlib only):
  1. dependencies   no paid/hosted-service SDK in pyproject, none outside the allow policy
  2. docker         every image in docker-compose*.yml is on the free-image policy
  3. secrets        no credential-shaped strings or credential files in the tree
  4. required env   no code that *requires* an API key / token via os.environ[...]
  5. workflows      CI uses no secrets besides GITHUB_TOKEN and no paid (larger) runners
  6. licenses       installed distributions that we depend on carry no non-free licence

Exit code 0 = $0 infrastructure holds; 1 = at least one problem (printed).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# --------------------------------------------------------------------------- policy

# Paid / hosted-account SDKs. Optional LLMs must be local (Ollama over HTTP) or a
# bring-your-own-key typed at runtime; the SDKs below must never be dependencies.
PAID_PACKAGES = {
    "openai",
    "anthropic",
    "cohere",
    "google-generativeai",
    "google-genai",
    "google-cloud-aiplatform",
    "mistralai",
    "groq",
    "together",
    "replicate",
    "ai21",
    "voyageai",
    "litellm",
    "langchain-openai",
    "langchain-anthropic",
    "boto3",
    "botocore",
    "aiobotocore",
    "azure-core",
    "azure-identity",
    "azure-storage-blob",
    "snowflake-connector-python",
    "databricks-sdk",
    "databricks-sql-connector",
    "datadog",
    "ddtrace",
    "newrelic",
    "sentry-sdk",
    "stripe",
    "twilio",
    "sendgrid",
    "pinecone",
    "pinecone-client",
    "kaggle",  # kaggle needs credentials; datasets are fetched by hand or --from
    "wandb",
    "comet-ml",
    "neptune",
    "mlflow-skinny-cloud",
    "hf-transfer-pro",
}

NON_FREE_LICENSE_TOKENS = (
    "sspl",
    "server side public",
    "business source",
    "bsl",
    "commons clause",
    "elastic license",
    "proprietary",
    "confluent community license",
    "rsal",
    "redis source available",
    "non-commercial",
    "noncommercial",
    "polyform",
)


# Docker images: (repo, predicate on tag). Anything unlisted is "unreviewed" and fails.
def _redis_ok(tag: str) -> bool:
    m = re.match(r"^(\d+)\.(\d+)", tag)
    # Redis 7.4+ is RSALv2/SSPL (non-free); 7.2 and earlier are BSD. Valkey is the free fork.
    return bool(m) and (int(m[1]), int(m[2])) <= (7, 2)


FREE_IMAGES = {
    "redis": _redis_ok,
    "valkey/valkey": lambda tag: True,
    "apache/kafka": lambda tag: True,
    "postgres": lambda tag: True,
    "python": lambda tag: True,
    "nginx": lambda tag: True,
    "busybox": lambda tag: True,
}
# Documented reasons for rejecting popular images (shown in the message).
NON_FREE_IMAGE_NOTES = {
    "redpandadata/redpanda": "Redpanda is Business Source Licence (source-available, not OSI-free); "
    "use apache/kafka (Kafka API compatible, Apache-2.0)",
    "bitnami/": "Bitnami images moved behind a paid subscription in 2025",
    "confluentinc/": "Confluent Community License is not OSI-free",
    "elasticsearch": "Elastic License / SSPL",
    "mongo": "SSPL",
}

SECRET_PATTERNS = {
    "aws access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY"),
    "github token": re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    "openai-style key": re.compile(r"\bsk-[A-Za-z0-9]{32,}"),
    "slack token": re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    "hugging face token": re.compile(r"\bhf_[A-Za-z0-9]{30,}"),
}
SECRET_FILE_NAMES = {".env", "kaggle.json", "credentials.json", "id_rsa", "id_ed25519"}
SECRET_FILE_SUFFIXES = (".pem", ".p12", ".pfx", ".key")

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".ruff_cache",
    ".pytest_cache",
    ".hypothesis",
    "lake",
    ".dagster",
    "target",
    "htmlcov",
}
TEXT_SUFFIXES = {
    ".py",
    ".md",
    ".yml",
    ".yaml",
    ".toml",
    ".json",
    ".txt",
    ".sh",
    ".mk",
    ".cfg",
    ".ini",
    ".sql",
    ".html",
    ".js",
    ".ts",
    "",
}

REQUIRED_ENV_RE = re.compile(
    r"""os\.environ\[\s*["'][A-Za-z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL)[A-Za-z0-9_]*["']\s*\]"""
)
ALLOWED_RUNNERS = {
    "ubuntu-latest",
    "ubuntu-22.04",
    "ubuntu-24.04",
    "macos-latest",
    "windows-latest",
}


# --------------------------------------------------------------------------- helpers


def normalize(name: str) -> str:
    return re.split(r"[\[<>=!~; ]", name.strip(), maxsplit=1)[0].lower().replace("_", "-")


def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            yield Path(dirpath) / fn


def declared_dependencies(root: Path) -> set[str]:
    path = root / "pyproject.toml"
    if not path.exists():
        return set()
    proj = tomllib.loads(path.read_text()).get("project", {})
    specs = list(proj.get("dependencies", []))
    for group in proj.get("optional-dependencies", {}).values():
        specs.extend(group)
    return {normalize(s) for s in specs if not s.startswith("agentguard[")}


def is_non_free_license(text: str) -> bool:
    low = text.lower()
    return any(
        re.search(rf"(?<![a-z]){re.escape(tok)}(?![a-z])", low) for tok in NON_FREE_LICENSE_TOKENS
    )


# --------------------------------------------------------------------------- checks


def check_dependencies(root: Path) -> list[str]:
    bad = declared_dependencies(root) & PAID_PACKAGES
    return [f"dependencies: '{n}' is a paid/hosted-account SDK; not allowed" for n in sorted(bad)]


def _image_problem(image: str) -> str | None:
    repo, _, tag = image.partition(":")
    repo = repo.removeprefix("docker.io/").removeprefix("library/")
    for prefix, note in NON_FREE_IMAGE_NOTES.items():
        if repo == prefix or repo.startswith(prefix):
            return f"docker: image '{image}' rejected: {note}"
    rule = FREE_IMAGES.get(repo)
    if rule is None:
        return (
            f"docker: image '{image}' is not on the reviewed free-image list "
            "(request it in .agents/requests.md)"
        )
    if not tag or tag == "latest":
        return f"docker: image '{image}' must pin a version tag (so its licence is knowable)"
    if not rule(tag):
        return f"docker: image '{image}' version is not under a free licence (redis > 7.2 is RSAL/SSPL)"
    return None


def check_docker_images(root: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted(root.glob("docker-compose*.y*ml")) + sorted(
        root.glob("**/docker-compose*.y*ml")
    ):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        for m in re.finditer(r"^\s*image:\s*['\"]?([^\s'\"#]+)", path.read_text(), re.M):
            problem = _image_problem(m.group(1))
            if problem:
                problems.append(f"{path.relative_to(root)}: {problem}")
    return sorted(set(problems))


def check_secrets(root: Path) -> list[str]:
    problems: list[str] = []
    for path in iter_files(root):
        rel = path.relative_to(root)
        if path.name in SECRET_FILE_NAMES or path.name.endswith(SECRET_FILE_SUFFIXES):
            problems.append(f"secrets: credential-style file '{rel}' present")
            continue
        if path.suffix not in TEXT_SUFFIXES or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(errors="ignore")
        except OSError:
            continue
        for label, rx in SECRET_PATTERNS.items():
            if rx.search(text):
                problems.append(f"secrets: {label} pattern in '{rel}'")
    return problems


def check_required_env(root: Path) -> list[str]:
    problems: list[str] = []
    for top in (
        "agentguard",
        "fraudlab",
        "app",
        "api",
        "pipeline",
        "streaming",
        "experiments",
        "scripts",
    ):
        for path in (root / top).glob("**/*.py") if (root / top).exists() else []:
            if path.name in {"doctor.py"} or "tests" in path.parts:
                continue
            for m in REQUIRED_ENV_RE.finditer(path.read_text(errors="ignore")):
                problems.append(
                    f"env: '{path.relative_to(root)}' requires {m.group(0)}; "
                    "keys must be optional (use os.environ.get and a fallback)"
                )
    return problems


def check_workflows(root: Path) -> list[str]:
    problems: list[str] = []
    # ci/ is accepted too, in case a workflow is parked there while the token lacks the `workflow` scope
    wf_dirs = [root / ".github" / "workflows", root / "ci"]
    for path in sorted(p for d in wf_dirs for p in d.glob("*.y*ml")):
        text = path.read_text()
        for m in re.finditer(r"secrets\.([A-Za-z0-9_]+)", text):
            if m.group(1) != "GITHUB_TOKEN":
                problems.append(f"workflows: {path.name} uses secrets.{m.group(1)}")
        for m in re.finditer(r"runs-on:\s*\[?\s*['\"]?([A-Za-z0-9_.\-]+)", text):
            if m.group(1) not in ALLOWED_RUNNERS:
                problems.append(
                    f"workflows: {path.name} uses non-default runner '{m.group(1)}' (may be paid)"
                )
    return problems


def check_installed_licenses(root: Path) -> list[str]:
    problems: list[str] = []
    for name in sorted(declared_dependencies(root)):
        try:
            md = metadata.metadata(name)
        except metadata.PackageNotFoundError:
            continue  # not installed in this env; CI installs the extras and re-runs
        # The free-text License field is often a full licence body (BSD text says "all rights
        # reserved"), so only trust it when it is a short, single-line name.
        lic = (md.get("License", "") or "").strip()
        short_lic = lic if len(lic) < 80 and "\n" not in lic else ""
        blob = " ".join(
            [md.get("License-Expression", "") or "", short_lic]
            + [c for c in md.get_all("Classifier", []) if c.startswith("License ::")]
        )
        if blob.strip() and is_non_free_license(blob):
            problems.append(f"licenses: '{name}' reports a non-free licence: {blob.strip()[:80]}")
    return problems


CHECKS = [
    ("dependencies", check_dependencies),
    ("docker images", check_docker_images),
    ("secrets", check_secrets),
    ("required env", check_required_env),
    ("workflows", check_workflows),
    ("installed licenses", check_installed_licenses),
]


def run_checks(root: Path = ROOT) -> dict[str, list[str]]:
    return {name: fn(root) for name, fn in CHECKS}


def main(argv: list[str] | None = None) -> int:
    results = run_checks(ROOT)
    failed = False
    for name, problems in results.items():
        status = "PASS" if not problems else "FAIL"
        print(f"[{status}] {name}")
        for p in problems:
            print(f"        - {p}")
        failed |= bool(problems)
    if os.environ.get("DOCTOR_JSON"):
        Path(os.environ["DOCTOR_JSON"]).write_text(json.dumps(results, indent=2))
    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    print(
        ("doctor: FAIL" if failed else "doctor: OK ($0 infrastructure holds)")
        + f" @ {sha or 'no-git'}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
