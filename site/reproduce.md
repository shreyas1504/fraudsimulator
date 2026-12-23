# Reproduce everything

Everything runs on a laptop with no keys, tokens or paid services. `make doctor` fails if any of those becomes
necessary.

```
git clone https://github.com/shreyas1504/fraudsimulator.git
cd fraudsimulator
make setup setup-lab setup-app
make doctor reproduce        # every experiment from its fixed seed, then the README table
make app                     # the Streamlit app: Agent Checkout Arena and the lab pages
make serve                   # the scoring API (set REDIS_URL to use Redis; docker compose up starts both)
```

Each experiment writes one results file with its provenance. The task gates run each experiment twice and require the
same results hash; timing metrics are flagged volatile and kept out of that hash. The ULB and PaySim parts of the lab
need the two public files placed by hand and pinned in `data/manifest.json`. Without them, those parts are skipped and
the skip is recorded.

## Build this site

```
python -m mkdocs build --strict     # into build/site; the results page is rendered from results/
python scripts/check_links.py       # builds it again and checks every link, offline
python scripts/gen_readme.py --check
```

The last command checks the README and this site: every decimal and percentage must be a value in some results file.

## Check a launch

```
python scripts/launch_gate.py --launch 4          # fast checks
python scripts/launch_gate.py --launch 4 --full   # plus the whole test suite and make reproduce, clean environment
```
