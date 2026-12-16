# Deploying the app (free hosts)

The Streamlit app (`app/Home.py` plus `app/pages/`) needs no backend, no database, no API key and no
upload: the Agent Checkout Arena runs the real firewall in-process, and every other page reads the
committed `results/` folder. Either free host below works; both put idle apps to sleep, which is why
the Arena shows a wake-up note.

What the app needs at runtime:

- A current Python 3 (as pinned in `pyproject.toml`) and `pip install -e ".[product,app]"`, which `app/requirements.txt` does.
- The `results/` folder from the repository (committed; nothing is generated at start-up).
- No secrets and no environment variables. `AGENTGUARD_RESULTS_DIR` exists only for tests.

## Streamlit Community Cloud

1. Sign in at share.streamlit.io with the GitHub account that can read the repository.
2. **Create app** > **Deploy a public app from GitHub**: repository `shreyas1504/fraudsimulator`,
   branch `main`, main file path `app/Home.py`.
3. Advanced settings: the newest Python the host offers. Leave secrets empty.
4. Deploy. The host installs `app/requirements.txt` (it sits next to the main file) and starts
   `streamlit run app/Home.py`.

## Hugging Face Space (Docker)

1. Create a Space with the **Docker** SDK (blank template), public, free CPU hardware.
2. Push a copy of this repository to the Space, with `app/Dockerfile` copied to the Space root as
   `Dockerfile`, and add this front matter at the top of the Space's `README.md`:

   ```yaml
   ---
   title: AgentGuard
   sdk: docker
   app_port: 7860
   ---
   ```

3. The Space builds the image (`pip install -e ".[product,app]"`) and serves
   `streamlit run app/Home.py` on port 7860.

Locally, the same image: `docker build -f app/Dockerfile -t agentguard-app .` and
`docker run -p 7860:7860 agentguard-app`, then open localhost:7860.

## Checking a deployment

Open the URL with no upload and no sign-in. The home page, the Arena and the five lab pages
(results overview, leaky vs honest, leaderboard, decision lab, queue simulator) must render with the
honesty banner and no "Could not read" errors. `tests/root/m7_app` runs the same checks against the
committed results with Streamlit's AppTest.

Creating the hosted app needs the owner's account, so it is a manual step, logged as D-12 in
`.agents/DECISIONS_NEEDED.md`. Record the URL there once it loads.

The scoring API (`api/`, `docker-compose.yml`) is separate: it needs a Redis server, so it is not
part of the free app deployment.
