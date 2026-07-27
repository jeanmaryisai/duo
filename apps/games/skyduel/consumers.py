"""Arena socket: intent in, snapshots out.

The loop, the fan-out and the settle path are shared with the race and live in
`apps.games.core.realtime`. What is here is only what makes this game this game:
which map the sim should build, and how a final snapshot becomes a score.
"""
from __future__ import annotations

from apps.games.core.realtime import SimConsumer, SimManager

from .sim import Arena

manager = SimManager(Arena)


class ArenaConsumer(SimConsumer):
    manager = manager
    channel_prefix = "arena"

    def sim_kwargs(self, match) -> dict:
        return {"map_name": (match.config or {}).get("map")}

    def score_from(self, snapshot: dict) -> dict:
        return {str(p["id"]): {"kills": p["k"], "deaths": p["d"]}
                for p in snapshot["planes"]}
