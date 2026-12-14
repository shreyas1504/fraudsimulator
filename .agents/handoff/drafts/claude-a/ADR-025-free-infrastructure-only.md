# ADR-025: Free-infrastructure-only policy (evidence)

- Status: proposed (evidence section drafted by claude-a, X3)
- Context task: x3-eval

## Evidence
- The whole X3 evaluation (41,000 sessions, six configurations calibrated and evaluated, 1,000
  bootstrap resamples) and the adaptive attacker (630 goals of up to 1,000 queries, hardening,
  re-calibration) run on one laptop in about 4 minutes each with `make product-x3`; no network,
  database, GPU or API key (a test imports every X3 module with no network client loaded).
- The benchmark is regenerated, not downloaded: `make product-bench` writes the release and
  checks it against the committed manifest; the scoring script reproduces the published numbers
  from it (tested).
- The optional LLM attacker is off; if enabled it may only replay cached outputs in
  configs/agentguard/llm_cache/.
- The gate reproduces both experiments twice with identical results hashes.
