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
from apps.games.core.services import apply_system_result

from .arena_manager import manager


class ArenaConsumer(AsyncWebsocketConsumer):
    session = None

    async def connect(self):
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return

        self.match_id = int(self.scope["url_route"]["kwargs"]["match_id"])
        ok, player_ids = await self._authorize()
        if not ok:
            await self.close(code=4403)
            return

        self.session = manager.session(self.match_id, player_ids)
        self.session.subscribers.add(self)
        await self.accept()
        await self.send(text_data=json.dumps({"type": "arena.hello", "payload": {"you": self.user.pk}}))
        if len(self.session.subscribers) == 2:
            manager.start(self.session)
            await self.session.publish({"kickoff": True, **self.session.arena.snapshot()})

    async def disconnect(self, code):
        if self.session:
            self.session.subscribers.discard(self)

    async def receive(self, text_data=None, bytes_data=None):
        if not self.session:
            return
        try:
            frame = json.loads(text_data or "{}")
        except json.JSONDecodeError:
            return
        if frame.get("type") == "arena.input":
            self.session.arena.set_input(self.user.pk, frame.get("payload") or {})

    async def send_snapshot(self, snapshot: dict) -> None:
        await self.send(text_data=json.dumps({"type": "arena.tick", "payload": snapshot}))
        if snapshot.get("over"):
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
        couple = get_active_couple(self.user)
        if couple is None:
            return False, []
        match = Match.objects.filter(pk=self.match_id, couple=couple).first()
        if match is None:
            return False, []
        return True, [u.pk for u in couple.members()]
