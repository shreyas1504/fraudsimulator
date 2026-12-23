# Video script: 3 minutes

Target length 3:00, about 420 spoken words. Screen directions are in brackets. Every number is read from a results file
(named at the end) and checked by `scripts/gen_readme.py --check`. Recording and upload are owner steps (see
`.agents/DECISIONS_NEEDED.md`).

## 0:00 to 0:20. The problem

[Screen: an agent chat that ends in a checkout.]

AI agents are starting to pay for things for us. That creates new ways to steal: a web page that hijacks the agent, a
replayed or tampered payment, a look-alike merchant. Card fraud models were never built for that. So I built
AgentGuard, an open-source firewall that sits between the agent and the payment.

## 0:20 to 1:00. The demo

[Screen: the Agent Checkout Arena page. Run a benign session, then a prompt-injection session.]

Each payment goes through four layers: a signature check on what the user authorised, rules, an intent check that
compares the cart with what the user asked for, and a behavioural model. A cost policy then decides approve, ask the
human, or decline. Here the injected cart doesn't match the user's request, so it's stopped, and the reason trace says
exactly why. Every decision lands in a hash-chained log: in testing it caught every tampering attempt, 1.0000, where a
plain log caught 0.0000.

## 1:00 to 1:45. Honest numbers

[Screen: the pre-registration file, then the results page of the site.]

Before each experiment I committed the target and the pass mark, so the goalposts can't move. The target was a 0.90
catch rate at no more than two human confirmations per thousand good payments. We got 0.8583. That's a miss, and the
site says so. The weak spot is a thief using the agent's real key, which this layer barely sees. The lab behind it
tests each idea first. A leaky evaluation would have shown a perfect 1.0000 on data where the honest number is 0.2916.
An amount-aware three-way decision cut simulated cost per 10,000 payments from 6305.89 to 1872.55 dollars.

## 1:45 to 2:30. The plumbing

[Screen: the docker-compose stack, then the incident postmortem.]

Features are computed once and served from Redis behind a FastAPI scoring service. They matched the offline batch
definitions on all 140,094 simulated events. To practise operations, I staged an incident: an upstream change that put
dollars where cents belong. It passes the schema. A drift monitor caught it in 40.8 simulated minutes. Left alone, it
would have cost 5351.93 dollars more in three days.

## 2:30 to 3:00. How it was built

[Screen: the board, the merge queue log, `make doctor reproduce`.]

Three AI coding agents built this in parallel, each owning its own files, each task gated by tests written first, and
a merge queue re-running every gate. It costs nothing to run, and one command reproduces every number. Everything is in
the repository and on the site. Thanks for watching.

## Sources

`results/agentguard/x2_latency.json`, `results/agentguard/x3_eval.json`, `results/lab/m1_leaky_vs_honest.json`,
`results/lab/m4_decision.json`, `results/lab/m2_parity.json`, `results/serving/m7_incident.json`.
