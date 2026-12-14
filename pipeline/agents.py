"""X1 agent sessions as payment_attempt events (source=agent) for the lab pipeline.

The X1 simulator (agentguard.sim, claude-a) is used as-is; this module only turns its sessions
into the event dicts the stream carries, keeps those inside a period, and can force a minimum number
of sessions per attack type so every type is present in small runs.
"""

from __future__ import annotations

from typing import Any

from streaming.schemas import message_key

__all__ = ["ATTACK_TYPES", "agent_events", "message_key"]

ATTACK_TYPES = (
    "prompt_injection",
    "mandate_tampering",
    "replay",
    "hijacked_credentials",
    "scope_creep_split",
    "typosquat_merchant",
    "runaway_retry",
)


def agent_events(
    seed: int,
    n_sessions: int,
    start_ts: float | None = None,
    end_ts: float | None = None,
    each_attack: int = 0,
) -> list[dict[str, Any]]:
    """Events of ``n_sessions`` mixed sessions plus ``each_attack`` sessions of every attack type,
    with ground truth, sorted by (event_ts, event_id).

    X1 starts a session every few seconds (a benchmark stream). Given a period [start_ts, end_ts),
    each session is moved to a start time drawn uniformly over the period (seeded), keeping the gaps
    between its own steps, and steps past the end are dropped; so agent traffic is spread over the
    days like card traffic instead of piling into the first hours.
    """
    import numpy as np

    from agentguard.sim import Simulator

    sim = Simulator(seed=seed)
    sessions = sim.generate(n_sessions)
    for attack in ATTACK_TYPES:
        sessions += sim.generate(each_attack, attack_type=attack)
    events: list[dict[str, Any]] = []
    if start_ts is None or end_ts is None:
        for s in sessions:
            events.extend(e.to_dict() for e in s.events)
    else:
        rng = np.random.default_rng(np.random.SeedSequence([seed, 2024]))
        starts = rng.uniform(start_ts, end_ts, len(sessions))
        for s, new_start in zip(sessions, starts, strict=True):
            dicts = [e.to_dict() for e in s.events]
            if not dicts:
                continue
            shift = float(new_start) - min(float(d["event_ts"]) for d in dicts)
            for d in dicts:
                d["event_ts"] = round(float(d["event_ts"]) + shift, 3)
            events.extend(d for d in dicts if d["event_ts"] < end_ts)
    return sorted(events, key=lambda e: (e["event_ts"], e["event_id"]))
