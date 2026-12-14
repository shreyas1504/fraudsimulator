# Contributing an attack pack to AgentPay-Bench

An attack pack is one Python file that adds a new attack type to the simulator and the benchmark.
The worked example is [`example_pack/ghost_addon.py`](example_pack/ghost_addon.py): copy it.

## What a pack declares

| Name | What it is |
| --- | --- |
| `ATTACK_TYPE` | A new `lower_snake_case` name, not one of the seven that exist. |
| `TAXONOMY` | `{"owasp_llm": [...], "mitre_atlas": [...]}` tags for the attack. |
| `PARAMS` | The attack's own configuration section (ranges are `[low, high]` pairs). |
| `generate(b, variant, params)` | Builds one attack session and returns the signed intent mandate. |

`b` is a fresh `SessionBuilder` (no user yet). The usual flow is: pick a user, plan a purchase,
browse, sign the intent, then do the attack. Set `b.fraud = True` at the step where the malicious
activity starts; legitimate steps the attack builds on (a victim's real payment before a replay)
stay unlabelled and are scored as `setup`. Everything random must come from `b.rng`, so a seed
gives one session.

## Rules

1. **Five distinct variants.** `variant` is 1 to 5 and each one must be a genuinely different
   pattern, not a re-seed. Variants 4 and 5 are held out of development in the benchmark
   protocol, so make them different enough to test generalisation.
2. **Deterministic.** The same seed gives the same session.
3. **Labelled.** At least one submitted payment is labelled fraud.
4. **Simulated only.** Use the simulator's merchants and users; never real names, cards or data.
5. **The firewall must be able to read it.** The validator runs every session through the
   default firewall; it must not raise.

## Check it

```bash
python scripts/package_bench.py validate-pack path/to/your_pack.py
```

It prints each problem and exits non-zero until the pack is ready. Then open a pull request that
adds your file under `agentguard/sim/attacks/` and registers it in the attack list; the
maintainers regenerate the splits and publish a new benchmark version, because adding an attack
changes the data (the released version stays frozen).

## What reviewers look for

A real threat model in the docstring, a cited taxonomy tag, an honest note on what the pack does
*not* cover, and a result you can reproduce with `python -m agentguard.bench.score`.
