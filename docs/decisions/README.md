# Architecture decision records

One file per decision actually made, in the [template](TEMPLATE.md) order: context, options considered,
decision, why not the others, evidence, consequences, revisit when. Evidence links point at files in this
repository, and every `results/...json#key` link is checked by `tests/root/adrs`, so an ADR cannot cite a
result that does not exist. Numbers quoted here come from those results files.

| ADR | Decision | Status |
| --- | --- | --- |
| [000](ADR-000-product-first-lab-second.md) | Ship the product first, the lab second, and hold the cut line | accepted |
| [001](ADR-001-time-split.md) | Time-ordered split instead of a random split | accepted |
| [002](ADR-002-metrics.md) | PR-AUC, recall at a fixed false-positive rate and cost, not accuracy or ROC-AUC | accepted |
| [021](ADR-021-agent-payment-firewall.md) | An agent-payment firewall over the other frontier options | accepted |
| [022](ADR-022-agent-payment-spec.md) | Model AP2-style signed mandates; other protocols are adapters | accepted |
| [023](ADR-023-ed25519.md) | Ed25519, not ECDSA, for mandate signatures | accepted |
| [024](ADR-024-rules-first-intent-verifier.md) | Rules-first intent verifier; an LLM only for ambiguous matches | accepted |
| [025](ADR-025-free-infrastructure-only.md) | Free infrastructure only | accepted |
| [026](ADR-026-canonical-mandate-and-adapters.md) | One canonical mandate schema; protocols plug in through adapters | accepted |
| [027](ADR-027-hash-chained-decision-log.md) | Hash-chained decision log rather than plain logging | accepted |
| [028](ADR-028-in-process-demo.md) | An in-process real demo rather than a hosted backend | accepted |

ADR-003 to ADR-020 are written with the launch that makes those decisions (launches 2 to 4); they are not
placeholders here because no evidence exists for them yet.
