"""Disc-table socket. The loop, the fan-out, the standing start and the settle
path are shared with the other live games and live in
`apps.games.core.realtime`; only the table's dials and the final tally are this
game's business."""
from __future__ import annotations

from apps.games.core.realtime import SimConsumer, SimManager

from .board import Board

manager = SimManager(Board)


class DiscsConsumer(SimConsumer):
    manager = manager
    channel_prefix = "table"

    def sim_kwargs(self, match) -> dict:
        config = match.config or {}
        return {
            # Which end is whose is decided here, not by the order the couple
            # happens to list its members in: the creator keeps the bottom, as
            # they did when this game was turn-based.
            "bottom": match.created_by_id,
            "per_player": int(config.get("discs", 4)),
            "layout_name": config.get("layout", "classique"),
            "seconds": float(config.get("seconds", 210)),
        }

    def score_from(self, snapshot: dict) -> dict:
        return {uid: {"across": snapshot["scored"].get(uid, 0),
                      "shots": snapshot["shots"].get(uid, 0)}
                for uid in snapshot["camps"]}
