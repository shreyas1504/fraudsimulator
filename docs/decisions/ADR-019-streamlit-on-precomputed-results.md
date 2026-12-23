# ADR-019: Streamlit on precomputed results, not a Next.js app or live retraining

- Status: accepted
- Date: 2026-12-23
- Task: m7-app

## Context
The public demo has to show the Agent Checkout Arena and the five lab pages (results overview, leaky vs honest,
leaderboard, decision lab, queue simulator) to a reader who has no keys and will not wait. Hosting must be free
(ADR-025), the numbers on screen must be the numbers in `results/` (the README rule), and every page must still render
when a results file is missing, because the app ships before every experiment has run.

## Options considered
- Streamlit, reading the committed `results/**/*.json` and figures, with the firewall running in-process.
- A Next.js front end over a small JSON API.
- A Streamlit or Next.js app that retrains the models at start-up and computes results live.

## Decision
The app is Streamlit (`app/Home.py`, `app/pages/`). Pages read the committed results through the shared loader
(`app/shell/results.py`), which validates each envelope and shows provenance; helpers in `app/shell/lab.py` hold no
hard-coded numbers. The only live computation is cheap and exact: the Arena runs the real firewall in-process
(ADR-028) and the decision lab recomputes the step-up and decline cut-offs from the cost inputs with M4's
`expected_costs`. Deploy targets are Streamlit Community Cloud and a Hugging Face Docker Space (`docs/deploy.md`).

## Why not the others
- Next.js: a better front end for a product with users, but it needs a second language, a build step and an API
  process to host, and it would duplicate the results loader and its provenance checks in TypeScript.
- Live retraining: it would show that the code runs, but start-up would take minutes, free hosts would time out, and
  the screen could disagree with `results/` (different machine, library version or seed handling). Reproduction
  belongs in `make reproduce`, which CI runs, not in the demo.

## Evidence
- The Arena's cold start is recorded as a volatile timing metric: `results/arena_coldstart.json#metrics.cold_start_seconds`.
- Every page renders with an empty results directory, and no page or shell helper hard-codes a number:
  `tests/root/m7_app/test_m7_app.py`, `tests/root/app_shell/test_app_shell.py`.
- The decision lab's cut-offs come from the same cost functions as M4's policy, which uses isotonic calibration on the
  simulator: `results/lab/m4_decision.json#metrics.simulator_chosen_calibrator`.

## Consequences
Deploys are a requirements file and a start command, and the numbers on screen cannot drift from the results files.
The price is a plainer UI, Streamlit's rerun-on-every-interaction model (fine at this scale), and a demo that shows
results rather than recomputing them; a reader who wants to see the experiments run has to clone the repository.

## Revisit when
Revisit if the app needs accounts, saved state or many concurrent users (then a real front end and API pay off), or if
a results file grows past what a free host can load at start-up.
