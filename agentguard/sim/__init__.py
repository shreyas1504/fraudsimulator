"""X1 agent commerce simulator.

Users issue Ed25519-signed intent mandates, agents shop simulated ``.example`` merchants, build
cart mandates bound to the intent by hash, and pay. The stream mixes benign sessions with the
seven AgentPay-Bench attack types (five variants each), every event carrying ground truth and
OWASP LLM / MITRE ATLAS tags. See ``configs/agentguard/sim.yaml`` for every rate and amount.

    from agentguard.sim import Simulator
    sessions = Simulator(seed=42).generate(1000)
"""

from agentguard.sim.config import SimConfig, load_config
from agentguard.sim.session import Session, Submission, stream_hash
from agentguard.sim.simulator import Simulator

__all__ = ["Session", "SimConfig", "Simulator", "Submission", "load_config", "stream_hash"]
