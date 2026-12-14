"""Attack packs: one module per AgentPay-Bench attack type, five variants each.

Every generator has the signature ``generate(b, variant, params) -> intent`` where ``b`` is a
fresh ``SessionBuilder`` (no user yet), ``variant`` is in 1..5 and ``params`` is the attack's
section of ``configs/agentguard/sim.yaml``. A generator sets ``b.fraud = True`` at the step
where the malicious activity starts. Variants 4 and 5 are held out of development by the X3
pre-registration, so each variant is a genuinely different pattern, not a re-seed.
"""

from __future__ import annotations

from collections.abc import Callable

from agentguard.sim.attacks import (
    hijack,
    injection,
    replay,
    retry,
    split,
    tampering,
    typosquat,
)
from agentguard.sim.session import SessionBuilder
from contracts.events import ATTACK_TYPES
from contracts.mandate import Mandate

Generator = Callable[[SessionBuilder, int, dict], Mandate]

GENERATORS: dict[str, Generator] = {
    "prompt_injection": injection.generate,
    "mandate_tampering": tampering.generate,
    "replay": replay.generate,
    "hijacked_credentials": hijack.generate,
    "scope_creep_split": split.generate,
    "typosquat_merchant": typosquat.generate,
    "runaway_retry": retry.generate,
}
VARIANTS = (1, 2, 3, 4, 5)

assert tuple(GENERATORS) == ATTACK_TYPES
