# Writing an app page

Pages live in `app/pages/`. Product pages are named `agent_*.py` (claude-a), lab pages `lab_*.py` (claude-b).
Every page must start with the shell preamble, which sets the title and shows the "all data is simulated" banner:

```python
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))  # pages/ -> app/
import streamlit as st
from shell import format_metric, load_results, start

start(st, "My page")
```

Rules enforced by `tests/root/app_shell` (and for pages, by the page smoke test that renders every file in `app/pages/`):

- The banner is on every page (`start` does it).
- Numbers shown to the user come from a results JSON through `load_results` and `format_metric`.
  Do not write numeric literals in displayed text or as displayed values.
- No network calls and no API keys; the page must render with no upload and no backend.
- Results live under `results/` (override with `AGENTGUARD_RESULTS_DIR` in tests).
