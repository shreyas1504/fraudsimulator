# Launch 4: polish, serving and the write-up

Version 4.0.0. All data is simulated unless a result says `public_third_party` (ULB, PaySim); nothing here is a
production system. Every number below is read from a file in `results/` with its provenance (git SHA, config hash, data
hash, seed).

## What shipped

- **The write-up as a site.** `site/` is built with mkdocs (`python -m mkdocs build --strict`). It holds the story, a
  results page rendered from every results file at build time, a model card, the simulator datasheet, a threat model, the
  lab notebook, a glossary and reproduction steps. The site's numbers are checked like the README's
  (`scripts/gen_readme.py --check`), and `scripts/check_links.py` checks every link offline, including links into this
  repository.
- **The scoring service (M7).** FastAPI `/score` validates a `payment_attempt`, reads and updates the card's features in
  Redis, scores with a logistic model and returns M4's three-way decision ([ADR-020](../decisions/ADR-020-fastapi.md)).
  The served features matched the offline definitions on all 6,631 replayed requests, with 0 mismatches. The model's
  test ROC-AUC is 0.9237. Latency including the feature lookup is published as a volatile metric. Source:
  `results/serving/m7_serving.json`.
- **The app's lab pages.** Results overview, leaky vs honest, leaderboard, decision lab and queue simulator, all on
  precomputed results ([ADR-019](../decisions/ADR-019-streamlit-on-precomputed-results.md)), with deploy files in
  [`docs/deploy.md`](../deploy.md).
- **A simulated incident with a blameless postmortem.** An upstream release puts whole dollars in `amount_cents`, which
  the schema accepts. Replayed through `/score`, the input drift monitor fires after 40.8 simulated minutes (97
  corrupted requests) and the fix leaves no measurable excess cost. Left undetected, the bug lets 38 of 55 frauds through
  instead of 19 and costs 5351.93 USD more over 3.2 simulated days. Source: `results/serving/m7_incident.json`;
  write-up in `site/postmortem-unit-change.md`.
- **Decision records ADR-019 and ADR-020.**
- **Career material.** Resume bullets ([`resume-bullets.md`](resume-bullets.md)) and a 3-minute video script
  ([`video-script.md`](video-script.md)), with every number traced.
- **Process.** CI splits `make reproduce` into parallel jobs, because the selection-bias experiment alone takes most of
  the old single job's time. All requests in `.agents/requests.md` are resolved and marked with the commits that resolved
  them.

## What did not work

Launch 4 adds no pre-registered experiment, so it adds no missed threshold. The misses from launches 1 to 3 stand as
reported in [launch1.md](launch1.md), [launch2.md](launch2.md) and [launch3.md](launch3.md). The incident replay found a
latent hazard that did not trigger: the online store divides by a card's median amount, which can be zero. It is filed to
the feature store's owner.

## Owner steps (not automated)

- A Zenodo DOI for the v4.0 release, the video upload, and turning on GitHub Pages for the site are logged with exact
  steps in `.agents/DECISIONS_NEEDED.md`.

## How to reproduce

```
make setup setup-lab setup-app
make doctor reproduce
python -m mkdocs build --strict && python scripts/check_links.py
python scripts/launch_gate.py --launch 4 --full
```
