#!/usr/bin/env python3
"""The site's results page, rendered from results/**/*.json at build time (never committed).

  scripts/gen_site.py            print the page (what `mkdocs build` puts in place of the marker)
  scripts/gen_site.py --out F    write it to F

``scripts/site_hooks.py`` calls ``render_page`` when mkdocs builds ``site/results.md``, so the page can
never drift from the results files. Each file shows its provenance (seed, git SHA, config and data
hashes, clean or dirty tree) and every scalar metric; timing metrics are marked volatile.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from contracts.results import validate_envelope  # noqa: E402

MARKER = "<!-- results-page (rendered by scripts/gen_site.py at build time) -->"
REPO = "https://github.com/shreyas1504/fraudsimulator"


def envelopes(root: Path) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for p in sorted((root / "results").rglob("*.json")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith("results/gates/"):
            continue
        try:
            env = json.loads(p.read_text())
            validate_envelope(env)
        except Exception:
            continue
        out.append((rel, env))
    return out


def fmt(v: Any) -> str:
    if isinstance(v, bool) or v is None:
        return str(v).lower()
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        return f"{v:.4f}"
    if isinstance(v, (list, tuple)):
        return f"list of {len(v)}"
    return str(v).replace("|", "\\|")


def rows(name: str, m: dict[str, Any]) -> list[str]:
    v = m.get("value")
    ci = f"[{fmt(m['ci_low'])}, {fmt(m['ci_high'])}]" if "ci_low" in m and "ci_high" in m else ""
    n = fmt(m["n"]) if isinstance(m.get("n"), int) else ""
    flag = "volatile" if m.get("volatile") else ""
    if isinstance(v, dict):
        flat = [(k, x) for k, x in v.items() if not isinstance(x, (dict, list))]
        if len(flat) == len(v):
            return [f"| `{name}.{k}` | {fmt(x)} | | | {flag} |" for k, x in flat]
        return [f"| `{name}` | nested, see the file | | | {flag} |"]
    return [f"| `{name}` | {fmt(v)} | {ci} | {n} | {flag} |"]


def render_page(root: Path = ROOT) -> str:
    out = []
    for rel, env in envelopes(root):
        prov = env["provenance"]
        prereg = env.get("preregistration")
        out += [
            f"## `{rel}`",
            "",
            f"[{env['experiment']}]({REPO}/blob/main/{rel}) · task `{env['task']}` · "
            f"{env['data_kind']} data · seed {prov['seed']} · git `{prov['git_sha'][:10]}` · "
            f"config `{prov['config_hash'][:12]}` · data `{prov['data_hash'][:12]}` · "
            f"{'dirty tree' if prov['git_dirty'] else 'clean tree'}"
            + (f" · pre-registration [{prereg}]({REPO}/blob/main/{prereg})" if prereg else ""),
            "",
            "| Metric | Value | CI | n | |",
            "|---|---|---|---|---|",
        ]
        for name in sorted(env["metrics"]):
            out += rows(name, env["metrics"][name])
        out.append("")
    return "\n".join(out) if out else "No results files yet."


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    page = render_page(args.root)
    if args.out:
        args.out.write_text(page + "\n")
    else:
        print(page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
