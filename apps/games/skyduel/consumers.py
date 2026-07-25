"""Arena socket: intent in, snapshots out.

The client never sends a position. It sends turn/thrust/fire, the server
simulates, and every snapshot the client receives is interpolated toward. That
is what keeps two browsers on two different networks looking at the same sky.
"""
from __future__ import annotations

import json

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from apps.couples.services import get_active_couple
from apps.games.core.engine import ActionError
from apps.games.core.models import Match
from apps.games.core.services import apply_system_result, mark_live

from .arena_manager import manager


class ArenaConsumer(AsyncWebsocketConsumer):
    session = None

    async def connect(self):
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return

        self.match_id = int(self.scope["url_route"]["kwargs"]["match_id"])
        ok, player_ids, map_name = await self._authorize()
        if not ok:
            await self.close(code=4403)
            return

        self.session = manager.session(self.match_id, player_ids, map_name=map_name)
        self.session.subscribers.add(self)
        await self.accept()
        await self.send_control("arena.hello", {"you": self.user.pk})
        # The arena is authoritative for the live dogfight: it starts itself
        # the instant both pilots are connected. The engine's `ready` action is
        # not on this path — a browser that never sends it must not be able to
        # keep the game from starting.
        if len(self.session.subscribers) >= 2:
            await self._launch()
        else:
            # Alone in the sky. Without this the canvas would just sit empty and
            # look broken; instead the client shows "waiting for your partner".
            await self.send_control("arena.waiting", {"you": self.user.pk, "reason": "alone"})

    async def _launch(self) -> None:
        manager.start(self.session)
        # SETUP -> LIVE: the arena, not a turn-based action, is what starts
        # skyduel, so the status transition happens here (status only; the
        # result still settles through apply_system_result).
        await database_sync_to_async(mark_live)(self.match_id)
        await self.session.publish({"kickoff": True, **self.session.arena.snapshot()})

    async def disconnect(self, code):
        if not self.session:
            return
        self.session.subscribers.discard(self)
        # The run loop pauses itself once it sees fewer than two subscribers.
        # Tell the lone survivor, so their canvas shows "waiting" instead of a
        # frozen dogfight. When the partner reconnects, connect() relaunches.
        if len(self.session.subscribers) == 1:
            await self.session.notify("arena.waiting", {"reason": "partner_left"})

    async def receive(self, text_data=None, bytes_data=None):
        if not self.session:
            return
        try:
            frame = json.loads(text_data or "{}")
        except json.JSONDecodeError:
            return
        if frame.get("type") == "arena.input":
            self.session.arena.set_input(self.user.pk, frame.get("payload") or {})

    async def send_control(self, event_type: str, payload: dict) -> None:
        await self.send(text_data=json.dumps({"type": event_type, "payload": payload}))

    async def send_snapshot(self, snapshot: dict) -> None:
        await self.send_control("arena.tick", snapshot)
        if snapshot.get("over"):
            # An explicit end signal so the client doesn't have to sniff the
            # tick. The authoritative, persisted result still arrives on the
            # room socket as `match.state` after apply_system_result settles.
            await self.send_control(
                "arena.result",
                {"winner": snapshot.get("winner"), "planes": snapshot.get("planes", [])},
            )
            await self._settle(snapshot)

    async def _settle(self, snapshot):
        # Both consumers see the final tick; apply_system_result is idempotent
        # enough because the match closes on the first call and rejects the
        # second (`match.is_open` is False by then). This is the arena's own
        # server-side settle path — the only place a skyduel result can be
        # posted from (see CLAUDE.md invariant #3).
        score = {str(p["id"]): {"kills": p["k"], "deaths": p["d"]} for p in snapshot["planes"]}
        try:
            await database_sync_to_async(apply_system_result)(
                self.match_id, score, snapshot.get("winner"),
            )
        except (ActionError, Match.DoesNotExist):
            pass
        manager.drop(self.match_id)

    @database_sync_to_async
    def _authorize(self):
        """Membership check plus the one bit of match config the sim needs."""
        couple = get_active_couple(self.user)
        if couple is None:
            return False, [], None
        match = Match.objects.filter(pk=self.match_id, couple=couple).first()
        if match is None:
            return False, [], None
        return True, [u.pk for u in couple.members()], (match.config or {}).get("map")
