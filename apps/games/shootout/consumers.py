"""Shooting-contest socket. The loop, the fan-out and the settle path are shared
with the dogfight and the race and live in `apps.games.core.realtime`; only the
court's dials and the final tally are this game's business."""
from __future__ import annotations

from apps.games.core.realtime import SimConsumer, SimManager

from .court import Court

manager = SimManager(Court)


class ShootoutConsumer(SimConsumer):
    manager = manager
    channel_prefix = "shootout"

    def sim_kwargs(self, match) -> dict:
        config = match.config or {}
        return {
            "seconds": float(config.get("seconds", 120)),
            "sway": float(config.get("sway", 0.85)),
            "period": float(config.get("period", 7.0)),
            "drift": float(config.get("drift", 0.0)),
        }

    def score_from(self, snapshot: dict) -> dict:
        return {str(p["id"]): {"made": p["made"], "shots": p["shots"],
                               "swishes": p["swishes"]}
                for p in snapshot["players"]}
