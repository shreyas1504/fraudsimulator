# Decisions only the owner can make

Append-only. Everyone keeps working on other tasks; nothing here blocks the build unless marked BLOCKING.
Entry format: `## D-<A|B|C>-<n> <title>  (from: <who>, status: open|answered)` then context, options, recommended default.
IDs carry the worker letter (A = claude-a, B = claude-b, C = cursor); get the next one from main with
`scripts/agent_next_id D <worker>`. D-1 to D-11 are the old numbering.

## D-1 Rename the GitHub repository  (from: cursor, status: open)
The local project is renamed. The remote rename is yours to run (it was deliberately not executed):

    gh repo rename agentguard --repo shreyas1504/fraudsimulator --yes
    git remote set-url origin https://github.com/shreyas1504/agentguard.git

Details and the optional local-folder rename: `docs/RENAME.md`. Default: do it before launch 1.

## D-2 Message broker licence: Apache Kafka instead of Redpanda  (from: cursor, status: open)
The plan names Redpanda (ADR-011). Redpanda Community is Business Source Licensed (source-available, not OSI-free),
and your hard rule says `make doctor` must fail on any non-free dependency, so `make doctor` rejects the
`redpandadata/redpanda` image. Task `m2b-streaming` therefore uses the Apache-2.0 `apache/kafka` image (KRaft, single node,
same Kafka API, no ZooKeeper), and ADR-011 will record Redpanda as the drop-in alternative.
Options: (a) keep Apache Kafka (recommended, default in the task card); (b) allow Redpanda by adding an explicit,
documented exception to `scripts/doctor.py`. Also: Redis server images above 7.2 are non-free; `doctor` allows only
`redis:<=7.2` and `valkey/valkey`.

## D-3 Pin the Kaggle dataset checksums  (from: cursor, status: closed: both sha256 pinned in data/manifest.json, eab2eff (owner, 2026-12-15))
ULB creditcard and PaySim need a Kaggle login (free) and are not redistributable, so no agent can download them and no
credentials are used anywhere. Download both by hand, then: `python scripts/download_data.py pin ulb paysim` and commit
`data/manifest.json`. Until then M1/M3 run on the labelled synthetic stand-in in CI and the real-data parts skip with a message.

## D-4 Publishing steps that need your accounts  (from: cursor, status: open)
Free, but only you can do them (tokens are typed by you at publish time, never stored in the repo):
Hugging Face Datasets upload and Space mirror, Zenodo DOI, PyPI upload of `agentguard`, Streamlit Community Cloud app
creation, GitHub Pages enable. Exact commands will be written into `docs/launch/launch*.md` by the launch-gate tasks.

## D-5 Run the Claude workers in a sandbox  (from: cursor, status: open)
`scripts/run_agent.sh` starts Claude Code with `--dangerously-skip-permissions`. Run it inside a devcontainer or a
throwaway VM without access to your home directory or credentials (plan: "Making it run back to back").

## D-6 Branch protection / auto-merge result  (from: cursor, status: open)
See the end of the P0b report in `.agents/handoff/cursor.md` for what was configured on GitHub and what, if anything, you must do by hand.

## D-7 GitHub push needs the `workflow` scope; running in local merge-queue mode  (from: cursor, status: closed: token has the workflow scope and origin/main == main since c0700a4 (2026-12-15))
Nothing has been pushed: `origin/main` is still the initial commit. The token cannot push `.github/workflows/ci.yml`,
and `gh` in the agent sandbox cannot read your keyring token. Everything works locally meanwhile: finished task branches
are merged into local `main` by `scripts/merge_queue.py`, which re-checks ownership, the gate evidence, and re-runs the
gate in a clean worktree. To go online, once, from your own terminal:

    gh auth refresh -h github.com -s workflow
    scripts/sync_remote.sh        # push main + tags, then scripts/setup_github.sh (auto-merge, protect main)

Until then the CI file exists in the tree but never runs, so the independent check is the merge queue. After the push, PRs
auto-merge on GitHub and `merge_queue.py` can be stopped. This also resolves D-6 (branch protection is applied by `setup_github.sh`).
Closed 2026-12-15: main is pushed and GitHub's main equals local main. The plan has changed since this was written:
only the merge queue merges (REQ-13), so PRs do not auto-merge and the queue keeps running and pushes main after each
merge. `setup_github.sh` now turns auto-merge off and only protects main against force-push and deletion.

## D-8 macOS needs libomp for LightGBM  (from: cursor, status: answered)
`make setup-lab` installs LightGBM, which loads `libomp` at import time and fails on a Mac without it
(`Library not loaded: @rpath/libomp.dylib`). Fix: `brew install libomp` (free). Already done on this machine.
Linux CI is unaffected. Also: `make setup` followed by `make setup-lab` runs setup twice; if the lab install ever
fails with `No such file ... .venv/bin/<script>`, just re-run `make setup-lab`.

## D-9 Publishing AgentPay-Bench v1.0 needs your accounts  (from: cursor, status: open)
The release is built and verified locally: `make bench-release` writes `dist/agentpay-bench/` (data, manifest, baseline
decisions, expected scores, dataset card with CC-BY-4.0 notice and checksums, `CITATION.cff`, contribution guide). Nothing
has been uploaded. To publish (free):
1. Hugging Face Datasets: create an account, then `pip install huggingface_hub`, `huggingface-cli login`, and
   `huggingface-cli upload <you>/agentpay-bench dist/agentpay-bench . --repo-type dataset`. The card `README.md` has the
   YAML front matter the Hub expects.
2. Zenodo (DOI): connect your GitHub account at zenodo.org, enable the repository, then publish a GitHub release (tag
   `bench-v1.0.0`); Zenodo archives it and mints the DOI. Add the DOI to `CITATION.cff` (`doi:` field) and to the card,
   then rebuild.
3. Replace `repository-code` in `CITATION.cff` if the repository is renamed (D-1).
Until then every doc must say "available from the repository", not "on Hugging Face".

## D-10 M5 queue: the pre-registered validity check is underpowered  (from: claude-b, status: answered: amend (owner, 2026-12-14); amendment text is cursor's, see REQ-9)
`docs/preregistration/m5-queue.md` requires the simulated M/M/c mean wait (c=10, 100,000 arrivals) to be within 5% of
Erlang-C at rho 0.5, 0.8, 0.95. The official run failed (relative errors 0.112, 0.038, 0.078), so per the
pre-registration no policy result is reported (`results/lab/m5_queue.json`, `policy_results_withheld: true`).
Evidence that the check, not the engine, is the problem (both in the same JSON): the same check on 40 seeds passes only
45%, 52.5% and 20% of the time; 2,000,000-arrival runs give signed errors within about +-5% and centred on zero.
Options (yours or cursor's; I will not edit a pre-registration):
1. Amend the pre-registration (dated amendment): e.g. 2,000,000 arrivals, or pass when |error| < 5% or within
   3 standard errors; then I rerun m5-queue unchanged otherwise.
2. Keep it as is: M5-queue is reported as "validity failed, no policy result".
Note for either choice: the withheld table shows a small expected-loss gain at utilisation 1.0 (+1.4%), so the
">= 10% at utilisation >= 1.0" criterion would likely miss at that level even after a rerun.

## D-11 M6 red-team: only 267 test frauds exist, not the 2,000 pre-registered  (from: claude-b, status: answered: accept n = 267 as the stated deviation, no rerun (owner, 2026-12-14))
`docs/preregistration/m6-redteam.md` reports evasion on "2,000 fraudulent test transactions". With the simulator as
M3 fixed it (21 days, time-ordered 60/20/20), the test period holds 267 frauds, so all 267 were attacked and the CIs are
wider (stated in `results/lab/m6_redteam.json` limitations). Results: criteria 1 and 2 pass; 3 (evasion >= 0.30 at
Q=1000) misses at 0.240; 4 (retraining) misses (reduction 0.034, PR-AUC loss 0.027).
Options: 1. accept n = 267 as the reported deviation (no rerun); 2. amend the pre-registration to a longer simulation
for M6 only (the model would no longer be the exact M3 winner fit), then I rerun.

## D-12 Deploy the Streamlit app to a free host  (from: cursor, status: open)
The app is ready to deploy with no upload, no secrets and no backend (m7-app): `docs/deploy.md` has the steps for
Streamlit Community Cloud (main file `app/Home.py`, installs `app/requirements.txt`) and for a Hugging Face Docker
Space (`app/Dockerfile`, port 7860). Creating the hosted app needs your account, so I cannot do it.
Options: 1. Streamlit Community Cloud (simplest); 2. Hugging Face Space; 3. both. Once it loads, put the URL here and
I will check that every page renders with the banner and no "Could not read" errors, and link it from the README.

## D-C-1 Zenodo DOI for the v4.0 release  (from: cursor, status: open)
Owner step: it needs your Zenodo account, and I did not attempt it. Tag `v4.0` is pushed by the launch4-gate task.
Zenodo archives a GitHub *release*, not a bare tag, and only releases made after the repository is switched on.
1. Sign in at https://zenodo.org with GitHub (Log in, then "Log in with GitHub"), and authorise the Zenodo app.
2. Open https://zenodo.org/account/settings/github/, click "Sync now", and switch on `shreyas1504/fraudsimulator`.
3. Publish a release from the existing tag (your terminal): `gh release create v4.0 --verify-tag --title "AgentGuard v4.0 (launch 4)" --notes-file docs/launch/launch4.md`.
4. Wait a few minutes. The DOI appears at https://zenodo.org/account/settings/github/ next to the repository, and on the
   new upload's page ("Versions" lists the concept DOI, which always resolves to the latest version).
5. Put the version DOI in this entry. I will then add `doi:` to `CITATION.cff`, add the badge to `README.md` and
   `site/index.md`, and close this entry. Zenodo reads `CITATION.cff` for the title, authors and licence. Today it
   describes AgentPay-Bench; if you want the record to describe the whole project, say so and I will add a `.zenodo.json`.

## D-C-2 Record and upload the 3-minute video  (from: cursor, status: open)
Owner step: it needs your voice, your screen and your account, and I did not attempt it. The script is
`docs/launch/video-script.md` (about 420 words, timed sections, screen directions; every number traced to results).
1. `make app` and open the Agent Checkout Arena; `docker compose up` for the service shot; `python -m mkdocs serve` for
   the site (http://127.0.0.1:8000).
2. Record the screen with your voice over it (QuickTime: File > New Screen Recording, with the microphone on). Keep it
   at about 3 minutes.
3. Upload to YouTube as Unlisted or Public (title: "AgentGuard: a fraud firewall for AI-agent payments"), with the
   repository URL in the description.
4. Put the URL in this entry. I will link it from `README.md` and `site/index.md`.

## D-C-3 Turn on GitHub Pages for the write-up  (from: cursor, status: open)
Owner step: it changes repository settings, and I did not attempt it. `.github/workflows/pages.yml` builds `site/` on
every push to main and checks its links, but it deploys only when the repository variable `PAGES_ENABLED` is `true`,
so main stays green until then.
1. Settings > Pages > Build and deployment > Source: "GitHub Actions".
2. `gh variable set PAGES_ENABLED --body true` (or Settings > Secrets and variables > Actions > Variables).
3. Re-run the latest "pages" workflow on main (`gh workflow run pages.yml`). The site appears at
   https://shreyas1504.github.io/fraudsimulator/ (the `site_url` in `mkdocs.yml`; change it if the repository is
   renamed, D-1).
