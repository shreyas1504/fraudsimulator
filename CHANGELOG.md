# Changelog

All notable changes. Numbers are in [`docs/launch/`](docs/launch/) and come from `results/`.

## [1.0.0] - launch 1

### Added
- The leaky-versus-honest fraud-model result, with a one-change-at-a-time ablation (M1).
- AgentGuard: signed mandates (L1), policy rules (L2), intent verification (L3), behavioural model (L4), a cost-based
  decision and a hash-chained decision log (X2, X2b).
- AgentPay-Bench: simulator, three splits, seven attack types, held-out variants, an adaptive attacker (X1, X3).
- Agent Arena page, benchmark packaging and the integration adapters (X4, X5).
- Pre-registrations for every launch-1 experiment, written before the run, with filled-in results.
- Architecture decision records and the launch go/no-go script (`scripts/launch_gate.py`).

### Known problems
- The north-star catch rate, the false-block bound, the intent false-mismatch bound and the adaptive hardening
  condition were missed. Details: [`docs/launch/launch1.md`](docs/launch/launch1.md).
- M1 ran on a synthetic stand-in; the run on the real ULB data is pending.
