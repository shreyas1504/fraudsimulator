"""AgentPay-Bench: the X3 benchmark generator, scoring script and evaluation harness.

- ``agentguard.bench.generate``: the dev / cal / eval splits from the frozen X1 simulator;
- ``agentguard.bench.score``: decisions on a released split -> catch rates, friction, CIs;
- ``agentguard.bench.evaluate``: run, calibrate and fit a firewall configuration on a split;
- ``agentguard.bench.figures``: the heatmap and evasion curves, drawn from results JSON only;
- ``agentguard.bench.taxonomy``: attack types, OWASP / ATLAS tags, expected layers.
"""
