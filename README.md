# AgentGuard

**Agents can pay now. Who checks they should?**

AgentGuard is an open-source firewall and benchmark for AI-agent payments. It decides, in
under 50 ms, whether an agent's payment is what the user really authorized (signed mandates,
prompt-injection defense, human-confirmation step-up), and ships an open benchmark
(AgentPay-Bench) so any defense can be scored.

> **Status: under construction (pre-launch).** This README is replaced by an auto-generated,
> layered README (headline numbers read from `results/*.json`) at launch 1.
> All data is **simulated**. Nothing here is a production security system.

- Product brief and pre-registered north star: [`docs/PRD.md`](docs/PRD.md)
- Full build plan: [`docs/PLAN.md`](docs/PLAN.md)
- Layout: `agentguard/` (the product), `fraudlab/` (the evidence base), `contracts/` (shared schemas)
- Cost: $0. No API keys, no paid services. `make doctor` enforces it.
- Licenses: Apache-2.0 code, CC-BY-4.0 data ([`LICENSES.md`](LICENSES.md))

## Why my first fraud model lied

The project started as a small Streamlit fraud demo (kept in [`legacy/`](legacy/)). Its model was
scored on its own training rows and the "rule-based" mode copied the label column. The lab
rebuilds it honestly and measures how much each mistake inflated the result.
(Numbers will appear here from `results/lab/` once experiment M1 has run.)

## Quick start

```bash
make setup      # creates .venv and installs the dev + product extras
make test       # unit tests
make doctor     # proves no paid service, secret or non-free dependency is required
```
