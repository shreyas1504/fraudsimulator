# ADR-000: Ship the product first, the lab second, and hold the cut line

- Status: accepted
- Date: 2026-12-14
- Task: p0-product-brief

## Context
The repository has two halves: AgentGuard (`agentguard/`), an open-source firewall and benchmark for AI-agent
payments, and the fraud lab (`fraudlab/`), the evidence that its numbers can be trusted. The first plan built the
foundation first and the flagship at weeks eight to ten, which risked nothing public existing if time ran out.
Three workers build in parallel, so the order also decides what each can start without waiting.

## Options considered
- Foundation first: the lab and the data pipeline, then the flagship product on top.
- Product first: a thin vertical slice of the flagship (launch 1), then the foundation in the order the product
  needs it, each later launch upgrading something launch 1 shipped in simple form.
- Two unrelated projects side by side.

## Decision
Product first, lab second. Launch 1 ships the firewall, the benchmark, the Agent Checkout Arena and the
honest leaky-versus-honest experiment on in-process data. Launches 2 to 4 route the events through the
pipeline, upgrade the behaviour model, cost policy and verifier, and polish. The cut line in `docs/PLAN.md`
(no Kalshi surveillance, no separate frontend, no real Kafka, no LaTeX paper) stays cut unless time remains.
Every upgrade is reported as a measured change against what launch 1 shipped.

## Why not the others
- Foundation first would have been the better engineering order and the worse outcome: the flagship would land
  last, with the least time to fix what its evaluation finds.
- Two unrelated projects would split attention and dilute what a reader sees; the lab only matters as evidence
  for the product.

## Evidence
- The launch 1 slice exists and its gates are green: [`results/agentguard/x3_eval.json`](../../results/agentguard/x3_eval.json),
  [`results/lab/m1_leaky_vs_honest.json`](../../results/lab/m1_leaky_vs_honest.json) and the
  [arena](../arena.md) all exist with green gates, and the lab experiments that came after them (M1, then M2) were scoped by what the product needed.
- The plan and its cut line: [`docs/PLAN.md`](../PLAN.md).
- The slice found real misses early (`results/agentguard/x3_eval.json#metrics.preregistered_thresholds_met`: the
  north star and the false-block bound were not met), early enough that launch 3 can target them.

## Consequences
- Something real and public exists from launch 1; the lab inherits a product that tells it what to measure.
- Launch 1 data is generated in process, so it says nothing yet about the pipeline; launch 2 owns that.
- Several components ship in a deliberately simple form first (the behaviour layer, the verifier, the cost
  policy) and are knowingly replaced later.

## Revisit when
The product slice stops being the thing people look at (for example, its misses are fixed and the lab becomes
the more useful half), or when the cut line is crossed because a cut item turns out to be needed.
