# AgentGuard: product requirements (one page)

Status: accepted. Owner: integrator (cursor). Last pre-registration edit: see `git log docs/PRD.md`.
Every number mentioned as a *target* below is a goal fixed before any evaluation is run.
Every number mentioned as a *result* lives in `results/**/*.json` with provenance, never here.

## Thesis

**Agents can pay now. Who checks they should?**

AgentGuard is an open-source firewall and benchmark that decides, in under 50 ms, whether an
AI agent's payment matches what the user actually authorized and was not manipulated on the
way: signed mandates, prompt-injection defense and a human-confirmation step-up. The
fraud-decisioning lab beneath it (`fraudlab/`) is the evidence that the product's numbers
can be trusted. Product first, lab as proof.

## Personas

| Persona | Who | What they need from the repo |
|---|---|---|
| Primary: **Fraud / risk engineer** | Fraud, risk and payment-platform builders, agent-framework teams | A check they can call before a payment clears, with an explainable reason |
| Secondary: **Security researcher** | People studying agent attacks | A versioned benchmark (AgentPay-Bench) mapped to OWASP LLM Top 10 and MITRE ATLAS, scored by one script |
| Secondary: **Hiring manager** (quant, fraud, data engineering) | Judges the author | Understands the project in 60 seconds; every claim is measured and reproducible |

## Jobs to be done

1. Check a payment before it clears, with an explainable reason trace.
2. Measure how a defense fails against attacks, before attackers do.
3. Tune how often the human is bothered versus how much risk is accepted.

## North-star metric (pre-registered)

**Attack catch rate at a fixed friction budget.**

- *Definition.* Over the AgentPay-Bench v1.0 seven attack types, the **macro-average catch rate**
  (an attack session counts as caught if the firewall declines it or steps it up to human
  confirmation and the simulated human rejects it), measured with the decision threshold set so
  that benign agent payments trigger **at most 2 human confirmations per 1,000** payments.
- *Pre-registered threshold (goal fixed now, before any evaluation is run).*
  - macro-average catch rate >= 0.90, **and** the lower bound of its 95% bootstrap CI >= 0.85
  - false-block (decline) rate on benign sessions <= 0.1%
  - p99 decision latency < 50 ms, excluding the optional LLM call
  - the full firewall beats every single layer on the macro-average (ablation)
- *Baselines named in every comparison.* Approve-all; a single amount-threshold rule; each
  single layer on its own.
- *Misses are published.* If the threshold is missed, the result is reported as a miss in the
  README's "What didn't work" section. The threshold is never edited after results exist: the
  git history of this file is the proof. Experiment-level pre-registrations live in
  `docs/preregistration/` and must be committed before the owner runs the experiment.
- *Scope.* Simulated sessions against simulated merchants. The number supports relative
  comparisons between defenses. It is not a real-world absolute rate.

### Guardrails
- False-block rate on benign sessions (above).
- p99 decision latency under 50 ms (above).
- Human confirmations per 1,000 benign payments is the *constraint* of the north star, and is
  reported next to it every time.

### Product-quality checks (not gates)
- Five people understand what it does within 60 seconds of seeing the Arena.
- `pip install` to first `check()` in under 5 minutes.
- The live demo cold-starts in under 15 seconds.

## Anti-goals

- Not a production security system. No real payment or customer data, ever.
- No real payment rails and no real merchants attacked. The attack generator only emits
  simulated sessions against simulated merchants.
- No paid service, no API key and no non-free dependency required to run or reproduce
  (`make doctor` enforces this). LLM features are optional plug-ins with cached outputs.
- No custom frontend, no Kalshi surveillance, no champion/challenger, no real Kafka cluster.
  They do not strengthen the one story.
- Not a claim that simulated numbers transfer to real fraud rates.

## Scope in one picture

```
agentguard/   the product: Mandate, layered firewall, SDK, simulator, AgentPay-Bench, Arena
fraudlab/     the evidence: leaky-vs-honest, cost policy, selection bias, queue sim, leaderboard, pipeline
contracts/    the only shared code: schemas and typed stubs both packages obey
```

## Launches

1. **Launch 1**: AgentGuard v1 (X1-X4) plus the leaky-vs-honest story (M1). Go/no-go gate: tests
   green, `make reproduce` works on a fresh clone, README numbers test green, `make doctor` green.
2. **Launch 2**: data-engineering story and protocol adapters.
3. **Launch 3**: evidence base upgrades AgentGuard's simple versions; improvement is reported as a number.
4. **Launch 4**: polish, write-up, DOI, video.

## Free infrastructure

Public GitHub plus Actions, Streamlit Community Cloud (Hugging Face Space mirror), Hugging Face
Datasets, Zenodo, GitHub Pages, PyPI. Heavy infrastructure runs on a laptop only. Cost target:
$0 per month, verified by `make doctor` in CI. Code is Apache-2.0, data is CC-BY-4.0
(see `LICENSES.md`).
