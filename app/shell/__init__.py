"""Shared app shell: honesty banner, results loader, number formatting.

Every page starts with ``start(st, title)``. Every number a page shows must come from a results
JSON (``load_results``) and be formatted by ``format_metric``; hard-coded numbers are rejected by
``tests/root/app_shell``.

Page snippet (works from ``app/Home.py`` and from any file in ``app/pages/``)::

    import sys
    from pathlib import Path
    sys.path.append(str(Path(__file__).resolve().parent.parent))  # pages/ -> app/
    import streamlit as st
    from shell import start
    start(st, "My page")
"""

from .banner import BANNER, start
from .results import Loaded, LoadedResults, format_metric, load_results, results_dir

__all__ = [
    "BANNER",
    "Loaded",
    "LoadedResults",
    "format_metric",
    "load_results",
    "results_dir",
    "start",
]
