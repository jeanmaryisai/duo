"""The dogfight's live session registry.

Everything that used to be here — the tick loop, the fan-out, the pause when a
pilot drops — now lives in `apps.games.core.realtime`, shared with the race.
What is left is the one thing that is specific to this game: which simulation to
build.
"""
from __future__ import annotations

from apps.games.core.realtime import SNAPSHOT_EVERY, TICK, SimManager, SimSession  # noqa: F401

from .sim import Arena

manager = SimManager(Arena)
