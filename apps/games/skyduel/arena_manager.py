"""One arena per match, alive only while someone is watching.

Kept in process memory on purpose: at two players per match there is nothing
to gain from putting 30 snapshots a second through Redis. If this ever needs
to scale past one ASGI worker, the arena moves behind a sticky-routing layer
and this module is the only thing that changes.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field

from .sim import Arena

TICK = 1 / 40
SNAPSHOT_EVERY = 2  # ticks — 20 snapshots per second on the wire

log = logging.getLogger(__name__)


@dataclass
class ArenaSession:
    match_id: int
    arena: Arena
    subscribers: set = field(default_factory=set)
    task: asyncio.Task | None = None

    async def run(self):
        last = time.perf_counter()
        tick_index = 0
        try:
            # The dogfight only runs while both pilots are watching. If one
            # drops the loop exits (a pause, not a crash); the arena state
            # survives on the session and resumes when they reconnect and the
            # count is back to two. This is what stops a lone survivor from
            # shooting at a ghost.
            while not self.arena.finished and len(self.subscribers) >= 2:
                await asyncio.sleep(TICK)
                now = time.perf_counter()
                dt = min(now - last, 0.1)  # never simulate a huge catch-up jump
                last = now
                self.arena.step(dt)
                tick_index += 1
                if tick_index % SNAPSHOT_EVERY == 0 or self.arena.finished:
                    await self.publish(self.arena.snapshot())
        except asyncio.CancelledError:  # pragma: no cover
            raise
        except Exception:  # noqa: BLE001
            log.exception("Arena %s crashed", self.match_id)

    async def publish(self, snapshot: dict) -> None:
        dead = []
        for consumer in list(self.subscribers):
            try:
                await consumer.send_snapshot(snapshot)
            except Exception:  # noqa: BLE001 - a closed socket must not stop the sim
                dead.append(consumer)
        for consumer in dead:
            self.subscribers.discard(consumer)

    async def notify(self, event_type: str, payload: dict | None = None) -> None:
        """Push a control event (waiting/paused/…), not a snapshot, to every
        subscriber. Used to tell a lone pilot the sky is on hold."""
        dead = []
        for consumer in list(self.subscribers):
            try:
                await consumer.send_control(event_type, payload or {})
            except Exception:  # noqa: BLE001
                dead.append(consumer)
        for consumer in dead:
            self.subscribers.discard(consumer)


class ArenaManager:
    def __init__(self) -> None:
        self._sessions: dict[int, ArenaSession] = {}

    def session(self, match_id: int, player_ids: list[int], map_name: str | None = None) -> ArenaSession:
        session = self._sessions.get(match_id)
        if session is None or session.arena.finished:
            session = ArenaSession(
                match_id=match_id, arena=Arena(player_ids, map_name=map_name)
            )
            self._sessions[match_id] = session
        return session

    def start(self, session: ArenaSession) -> None:
        if session.task is None or session.task.done():
            session.task = asyncio.create_task(session.run())

    def drop(self, match_id: int) -> None:
        session = self._sessions.pop(match_id, None)
        if session and session.task:
            session.task.cancel()


manager = ArenaManager()
