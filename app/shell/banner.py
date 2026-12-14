"""The honesty banner shown on every page."""

from __future__ import annotations

import contextlib
from typing import Any

BANNER = (
    "All data in this app is simulated. Every number comes from a results file produced by this "
    "repository, with its seed and git commit. Simulated results support relative comparisons "
    "between defenses; they are not real-world rates and no real payments are involved."
)


def start(st: Any, title: str) -> None:
    """Page preamble: title, then the banner. Safe to call once per page."""
    with contextlib.suppress(Exception):  # set_page_config may only run once, and not in every host
        st.set_page_config(page_title=f"AgentGuard: {title}", layout="wide")
    st.title(title)
    st.warning(BANNER, icon="⚠️")
