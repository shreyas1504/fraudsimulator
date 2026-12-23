"""mkdocs hook (``hooks:`` in mkdocs.yml): render the results page from results/**/*.json."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from gen_site import MARKER, ROOT, render_page


def on_page_markdown(markdown: str, page: Any, **_: Any) -> str:
    if MARKER in markdown:
        return markdown.replace(MARKER, render_page(ROOT))
    return markdown
