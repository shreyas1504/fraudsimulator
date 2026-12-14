# ADR-028: An in-process real demo rather than a hosted backend

- Status: accepted
- Date: 2026-12-14
- Task: x4-arena

## Context
The Agent Checkout Arena is the part of the project most people will see. It has to be honest (real decisions,
not a recording), free to host, and robust to a free host's cold starts.

## Options considered
- Run the real firewall inside the Streamlit process, with an in-memory state store.
- A hosted FastAPI backend the page calls.
- Replay recorded decisions from a results file.

## Decision
The page imports `agentguard` and calls `Firewall.check` in its own process. State is the in-memory store; the
shopper, intent and attack come from the seeded simulator; the policy is the one X3 calibrated when its results
file is present, else the packaged default, and the page says which. The memo is a template built from the reason
trace and verified against it. No backend, no network, no key. Ground-truth labels are shown only as demo
annotations and are never given to the firewall. Where the firewall misses (hijacked credentials) the page says
"not caught" and quotes the measured rate.

## Why not the others
- A hosted backend adds an always-on service to pay for and keep alive, and a failure mode the demo does not need.
- Replaying recorded decisions would look the same and prove nothing; a test patches `Firewall.check` and sees the
  page use its return value.

## Evidence
- The page and its logic: `app/pages/agent_arena.py`, `app/shell/arena.py`; tests in `tests/root/x4_arena` check
  that the page calls `Firewall.check`, works with sockets disabled and no key, and shows the miss.
- Cold start of the Python side is measured and recorded:
  [`results/arena_coldstart.json#metrics.cold_start_seconds`](../../results/arena_coldstart.json), against its
  budget `metrics.cold_start_seconds.budget`.
- The miss the page discloses: `results/agentguard/x3_eval.json#metrics.per_attack_catch_rate.value.hijacked_credentials`.
- Description of what is real and what is simulated: [`docs/arena.md`](../arena.md).

## Consequences
- Free, stateless and the same code the benchmark uses.
- Free-text intents are not possible: an intent must be signed by a simulated user's key, so the shopper is a seed.
- The measured cold start excludes the web server start and a sleeping host's wake-up; the page carries a note.

## Revisit when
The demo needs shared state across visitors or a real wallet, which would justify a backend.
