"""Race socket. The loop, the fan-out and the settle path are shared with the
dogfight and live in `apps.games.core.realtime`; only the circuit choice and the
final tally are this game's business."""
from __future__ import annotations

from apps.games.core.realtime import SimConsumer, SimManager

from .track import Track

manager = SimManager(Track)


class RaceConsumer(SimConsumer):
    manager = manager
    channel_prefix = "race"

    def sim_kwargs(self, match) -> dict:
        config = match.config or {}
        return {"track_name": config.get("track"), "laps": int(config.get("laps", 5))}

    def score_from(self, snapshot: dict) -> dict:
        return {str(c["id"]): {"laps": c["lap"], "best": c["best"]}
                for c in snapshot["cars"]}
