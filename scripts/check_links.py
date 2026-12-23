#!/usr/bin/env python3
"""Link check for the built site, offline ($0, deterministic).

  scripts/check_links.py              build the site (mkdocs --strict) into a temp dir and check it
  scripts/check_links.py --built DIR  check an already built site

Every href and src in the built HTML must resolve:
  - relative links: the target file exists, and a #fragment names an id in that page;
  - links into this repository on GitHub (blob/ or tree/ on main): the path exists in this checkout.
Other external links are listed but not fetched (no network in the gate).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO_PREFIXES = tuple(
    f"https://github.com/shreyas1504/fraudsimulator/{kind}/main/" for kind in ("blob", "tree")
)
SKIP_SCHEMES = ("mailto:", "javascript:", "data:")


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for k, v in attrs:
            if v is None:
                continue
            if k in ("href", "src"):
                self.links.append(v)
            elif k in ("id", "name"):
                self.ids.add(v)


def parse(path: Path) -> _Page:
    p = _Page()
    p.feed(path.read_text(errors="replace"))
    return p


def base_path(repo: Path = ROOT) -> str:
    """The URL path the site is served under (from mkdocs.yml `site_url`), e.g. `/fraudsimulator/`."""
    cfg = repo / "mkdocs.yml"
    url = (yaml.safe_load(cfg.read_text()) or {}).get("site_url", "") if cfg.is_file() else ""
    path = urlsplit(url or "/").path or "/"
    return path if path.endswith("/") else path + "/"


def _target(built: Path, page: Path, path: str, base: str) -> Path | None:
    if path.startswith("/"):
        if not path.startswith(base):
            return None
        t = (built / unquote(path[len(base) :])).resolve()
    else:
        t = (page.parent / unquote(path)).resolve() if path else page
    if t.is_dir():
        t = t / "index.html"
    return t


def check(built: Path, repo: Path = ROOT) -> tuple[list[str], int]:
    """Problems, and the number of external links that were not fetched."""
    problems: list[str] = []
    external = 0
    base = base_path(repo)
    pages = {p.resolve(): parse(p) for p in sorted(built.rglob("*.html"))}
    for page, parsed in pages.items():
        rel_page = page.relative_to(built.resolve()).as_posix()
        for link in parsed.links:
            if link.startswith(SKIP_SCHEMES) or link == "#":
                continue
            if link.startswith(REPO_PREFIXES):
                path = next(link[len(p) :] for p in REPO_PREFIXES if link.startswith(p))
                path = unquote(path.split("#")[0].split("?")[0]).rstrip("/")
                if path and not (repo / path).exists():
                    problems.append(f"{rel_page}: {link} points at a missing repo path '{path}'")
                continue
            parts = urlsplit(link)
            if parts.scheme or parts.netloc:
                external += 1
                continue
            target = _target(built.resolve(), page, parts.path, base)
            if target is None or not target.exists():
                problems.append(f"{rel_page}: broken link {link}")
                continue
            if parts.fragment and target.suffix == ".html":
                ids = pages[target].ids if target in pages else parse(target).ids
                if unquote(parts.fragment) not in ids:
                    problems.append(f"{rel_page}: {link} names a missing anchor")
    return problems, external


def build(out: Path, repo: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--quiet", "--site-dir", str(out)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--built", type=Path)
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="site-") as tmp:
        built = args.built
        if built is None:
            built = Path(tmp)
            r = build(built)
            if r.returncode != 0:
                print(r.stdout + r.stderr, file=sys.stderr)
                print("check_links: mkdocs build --strict failed", file=sys.stderr)
                return 1
        problems, external = check(built)
        pages = len(list(built.rglob("*.html")))
    for p in problems:
        print(f"check_links: {p}", file=sys.stderr)
    print(
        f"check_links: {pages} pages, {len(problems)} broken, {external} external links not fetched"
    )
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
