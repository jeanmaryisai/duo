"""The shared harness for a realtime game.

A realtime game is one whose truth is a simulation running on the server, not a
turn taken by a player. Two of duo's games work that way — the dogfight and the
race — and they differ only in what they simulate. Everything around that is the
same, and it lives here so there is exactly one copy of the parts that are easy
to get subtly wrong:

* the tick loop, which pauses when a partner drops instead of running on
  against a ghost;
* the fan-out, which must never let one closed socket stop the simulation;
* and, most importantly, **the settle path** — a realtime result is posted by
  the server through `apply_system_result` and is never reachable as a client
  action. That is invariant #3 in CLAUDE.md, and having it in one place is the
  point of this module.

A simulation only has to offer four things: `finished`, `step(dt)`,
`snapshot()` and `set_input(player_id, payload)`.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import suppress
from dataclasses import dataclass, field

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings

from apps.couples.services import get_active_couple

from .engine import ActionError
from .models import Match
from .services import apply_system_result, mark_live

TICK = 1 / 40
SNAPSHOT_EVERY = 2  # ticks — 20 snapshots per second on the wire

#: A standing start. Without it the simulation is live the instant the second
#: browser finishes connecting, which means one of you has had a second to look
#: at the board and the other is still waiting for the page to paint. Three
#: seconds, counted on the *server*, so both screens read the same number.
#: Overridable as `settings.SIM_COUNTDOWN`, and set to 0 under the test settings
#: — three real seconds on the front of every socket test buys nothing, and the
#: countdown gets a test of its own instead.
COUNTDOWN = 3.0

log = logging.getLogger(__name__)

#: Every manager ever built. Only used by the test suite, which has to be able
#: to clear process-global state between tests for *all* realtime games rather
#: than naming them one by one.
MANAGERS: list[SimManager] = []


@dataclass
class SimSession:
    match_id: int
    sim: object
    subscribers: set = field(default_factory=set)
    task: asyncio.Task | None = None
    #: Counted down once per session, not once per run. A partner who drops and
    #: reconnects resumes a race in progress — restarting the countdown there
    #: would hand whoever stayed a free three seconds of nothing happening, over
    #: and over.
    started: bool = False

    async def countdown(self, prefix: str) -> None:
        if self.started:
            return
        self.started = True
        seconds = int(getattr(settings, "SIM_COUNTDOWN", COUNTDOWN))
        if seconds <= 0:
            return
        for remaining in range(seconds, 0, -1):
            await self.notify(f"{prefix}.countdown", {"in": remaining})
            await asyncio.sleep(1.0)
        await self.notify(f"{prefix}.countdown", {"in": 0})

    async def run(self, prefix: str = "sim"):
        await self.countdown(prefix)
        last = time.perf_counter()
        tick_index = 0
        try:
            # The simulation only runs while both players are watching. If one
            # drops the loop exits (a pause, not a crash); the state survives on
            # the session and resumes when they reconnect and the count is back
            # to two. This is what stops a lone survivor playing against a ghost.
            while not self.sim.finished and len(self.subscribers) >= 2:
                await asyncio.sleep(TICK)
                now = time.perf_counter()
                dt = min(now - last, 0.1)  # never simulate a huge catch-up jump
                last = now
                self.sim.step(dt)
                tick_index += 1
                if tick_index % SNAPSHOT_EVERY == 0 or self.sim.finished:
                    await self.publish(self.sim.snapshot())
        except asyncio.CancelledError:  # pragma: no cover
            raise
        except Exception:
            log.exception("Simulation %s crashed", self.match_id)

    async def publish(self, snapshot: dict) -> None:
        dead = []
        for consumer in list(self.subscribers):
            try:
                await consumer.send_snapshot(snapshot)
            # Broad on purpose: one closed socket must never stop the
            # simulation for the player who is still watching.
            except Exception:
                dead.append(consumer)
        for consumer in dead:
            self.subscribers.discard(consumer)

    async def notify(self, event_type: str, payload: dict | None = None) -> None:
        """Push a control event (waiting/paused/…), not a snapshot, to every
        subscriber. Used to tell a lone player that things are on hold."""
        dead = []
        for consumer in list(self.subscribers):
            try:
                await consumer.send_control(event_type, payload or {})
            except Exception:      # same as `publish`: a dead socket is not an outage
                dead.append(consumer)
        for consumer in dead:
            self.subscribers.discard(consumer)


class SimManager:
    """One live simulation per match, alive only while someone is watching.

    Kept in process memory on purpose: at two players per match there is nothing
    to gain from putting 30 snapshots a second through Redis. If this ever needs
    to scale past one ASGI worker, the simulation moves behind a sticky-routing
    layer and this class is the only thing that changes.
    """

    def __init__(self, factory) -> None:
        self._factory = factory
        self._sessions: dict[int, SimSession] = {}
        MANAGERS.append(self)

    def session(self, match_id: int, player_ids: list[int], **kwargs) -> SimSession:
        session = self._sessions.get(match_id)
        if session is None or session.sim.finished:
            session = SimSession(match_id=match_id, sim=self._factory(player_ids, **kwargs))
            self._sessions[match_id] = session
        return session

    def start(self, session: SimSession, prefix: str = "sim") -> None:
        if session.task is None or session.task.done():
            session.task = asyncio.create_task(session.run(prefix))

    def drop(self, match_id: int) -> None:
        session = self._sessions.pop(match_id, None)
        if session and session.task:
            session.task.cancel()


class SimConsumer(AsyncWebsocketConsumer):
    """Intent in, snapshots out.

    The client never sends a position. It sends intent, the server simulates,
    and every snapshot the client receives is interpolated toward. That is what
    keeps two browsers on two different networks looking at the same thing.

    A subclass supplies its manager and two small hooks; it does not get to
    decide how a result is posted.
    """

    #: Set by the subclass.
    manager: SimManager = None
    #: Prefix for the control frames this game sends ("arena", "race", …).
    channel_prefix: str = "sim"

    session = None

    # --- hooks ------------------------------------------------------------
    def sim_kwargs(self, match) -> dict:
        """Extra arguments for the simulation, read from the match config."""
        return {}

    def score_from(self, snapshot: dict) -> dict:
        """`{str(user_id): {...}}` for the engine's `apply_result`."""
        raise NotImplementedError

    # --- lifecycle --------------------------------------------------------
    async def connect(self):
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return

        self.match_id = int(self.scope["url_route"]["kwargs"]["match_id"])
        ok, player_ids, kwargs = await self._authorize()
        if not ok:
            await self.close(code=4403)
            return

        self.session = self.manager.session(self.match_id, player_ids, **kwargs)
        self.session.subscribers.add(self)
        await self.accept()
        await self.send_control(f"{self.channel_prefix}.hello", {"you": self.user.pk})
        # The simulation is authoritative: it starts itself the instant both
        # players are connected. No client "ready" action is on this path — a
        # browser that never sends one must not be able to block the game.
        if len(self.session.subscribers) >= 2:
            await self._launch()
        else:
            # Alone. Without this the canvas would sit empty and look broken;
            # instead the client shows "waiting for your partner".
            await self.send_control(f"{self.channel_prefix}.waiting",
                                    {"you": self.user.pk, "reason": "alone"})

    async def _launch(self) -> None:
        # The kickoff snapshot goes out *before* the loop starts, so both
        # browsers have a board to draw behind the countdown rather than a black
        # box with a number over it.
        await self.session.publish({"kickoff": True, **self.session.sim.snapshot()})
        self.manager.start(self.session, self.channel_prefix)
        # SETUP -> LIVE: the simulation, not a turn-based action, is what starts
        # this game, so the status transition happens here (status only; the
        # result still settles through apply_system_result).
        await database_sync_to_async(mark_live)(self.match_id)

    async def disconnect(self, code):
        if not self.session:
            return
        self.session.subscribers.discard(self)
        # The run loop pauses itself once it sees fewer than two subscribers.
        # Tell whoever is left, so their canvas says "waiting" instead of
        # freezing. When the partner reconnects, connect() relaunches.
        if len(self.session.subscribers) == 1:
            await self.session.notify(f"{self.channel_prefix}.waiting",
                                      {"reason": "partner_left"})

    async def receive(self, text_data=None, bytes_data=None):
        if not self.session:
            return
        try:
            frame = json.loads(text_data or "{}")
        except json.JSONDecodeError:
            return
        if frame.get("type") == f"{self.channel_prefix}.input":
            self.session.sim.set_input(self.user.pk, frame.get("payload") or {})

    async def send_control(self, event_type: str, payload: dict) -> None:
        await self.send(text_data=json.dumps({"type": event_type, "payload": payload}))

    async def send_snapshot(self, snapshot: dict) -> None:
        await self.send_control(f"{self.channel_prefix}.tick", snapshot)
        if snapshot.get("over"):
            # An explicit end signal so the client doesn't have to sniff the
            # tick. The authoritative, persisted result still arrives on the
            # room socket as `match.state` after apply_system_result settles.
            await self.send_control(f"{self.channel_prefix}.result",
                                    {"winner": snapshot.get("winner"), **snapshot})
            await self._settle(snapshot)

    async def _settle(self, snapshot):
        # Both consumers see the final tick; apply_system_result is idempotent
        # enough because the match closes on the first call and rejects the
        # second (`match.is_open` is False by then). This is the server-side
        # settle path — the only place a realtime result can be posted from.
        # Both of those mean "somebody already settled it", which is the normal
        # case: the second consumer's call arrives after the match has closed.
        with suppress(ActionError, Match.DoesNotExist):
            await database_sync_to_async(apply_system_result)(
                self.match_id, self.score_from(snapshot), snapshot.get("winner"),
            )
        self.manager.drop(self.match_id)

    @database_sync_to_async
    def _authorize(self):
        """Membership check plus whatever config the simulation needs."""
        couple = get_active_couple(self.user)
        if couple is None:
            return False, [], {}
        match = Match.objects.filter(pk=self.match_id, couple=couple).first()
        if match is None:
            return False, [], {}
        return True, [u.pk for u in couple.members()], self.sim_kwargs(match)
