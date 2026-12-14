"""Online features: one Redis sorted set per card, scored by event time.

Per event: ZCOUNT over the open 1-hour and 24-hour ranges, ZRANGEBYSCORE over the open 30-day
range (devices and amounts), then ZADD the event and trim the set to the retention horizon. The
watermark lives in Redis too, so a restarted consumer keeps rejecting too-late events. CI uses
fakeredis; the same code runs against a real ``redis:7.2`` / valkey server.
"""

from __future__ import annotations

import statistics
from typing import Any

from fraudlab.features.definitions import (
    ALLOWED_LATENESS_SECONDS,
    DAY,
    HOUR,
    RETENTION_SECONDS,
    WINDOW_30D,
    Features,
)

SEP = "\x1f"  # unit separator: cannot appear in ids


class OnlineFeatureStore:
    def __init__(self, client: Any, namespace: str = "feat", _bug_accept_too_late: bool = False):
        self.r = client
        self.ns = namespace
        self._bug_accept_too_late = _bug_accept_too_late  # for the parity test's teeth only

    def key(self, card_id: str) -> str:
        return f"{self.ns}:card:{card_id}"

    @property
    def watermark_key(self) -> str:
        return f"{self.ns}:watermark"

    def process(self, event: dict[str, Any]) -> Features | None:
        t = float(event["event_ts"])
        raw = self.r.get(self.watermark_key)
        watermark = float(raw) if raw is not None else None
        if (
            watermark is not None
            and t < watermark - ALLOWED_LATENESS_SECONDS
            and not self._bug_accept_too_late
        ):
            return None
        k = self.key(event["card_id"])
        upper = f"({t!r}"
        pipe = self.r.pipeline(transaction=False)
        pipe.zcount(k, f"({t - HOUR!r}", upper)
        pipe.zcount(k, f"({t - DAY!r}", upper)
        pipe.zrangebyscore(k, f"({t - WINDOW_30D!r}", upper, withscores=True)
        c1, c24, members = pipe.execute()

        devices = {event["device_id"]}
        amounts = []
        for member, score in members:
            _, device, amount = (member.decode() if isinstance(member, bytes) else member).split(
                SEP
            )
            amounts.append(int(amount))
            if float(score) > t - DAY:
                devices.add(device)
        features = {
            "card_tx_count_1h": 1 + int(c1),
            "card_tx_count_24h": 1 + int(c24),
            "card_distinct_devices_24h": len(devices),
            "amount_vs_card_median_30d": (
                float(event["amount_cents"]) / float(statistics.median(amounts))
                if amounts
                else None
            ),
        }
        new_mark = t if watermark is None else max(watermark, t)
        member = SEP.join((event["event_id"], event["device_id"], str(int(event["amount_cents"]))))
        pipe = self.r.pipeline(transaction=False)
        pipe.zadd(k, {member: t})
        pipe.zremrangebyscore(k, "-inf", f"({new_mark - RETENTION_SECONDS!r}")
        pipe.set(self.watermark_key, repr(new_mark))
        pipe.execute()
        return features

    def replay(self, events: list[dict[str, Any]]) -> dict[str, Features | None]:
        return {e["event_id"]: self.process(e) for e in events}
