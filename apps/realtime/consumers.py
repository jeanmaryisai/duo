"""Room socket: one connection per person, per couple.

It joins two groups — the couple group (chat, mascots, presence) and a
private per-user group used to deliver match state that has been redacted for
that specific viewer. Game logic lives in engines, message semantics live in
handlers; this class only moves bytes and enforces membership.
"""
from __future__ import annotations

import json
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer

from apps.couples.services import get_active_couple
from apps.games.core.models import Match
from apps.games.core.services import state_for

from .handlers import get as get_handler

log = logging.getLogger(__name__)


class RoomConsumer(AsyncWebsocketConsumer):
    couple = None
    rate: dict

    async def connect(self):
        self.rate = {}
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4401)
            return

        self.couple = await database_sync_to_async(get_active_couple)(self.user)
        if self.couple is None:
            await self.close(code=4403)
            return

        await self.channel_layer.group_add(self.couple.group_name, self.channel_name)
        await self.channel_layer.group_add(self.user_group, self.channel_name)
        await self.accept()
        await self.broadcast("presence.join", {"user": self.user.pk})
        await self.send_event("room.ready", await self._bootstrap())

    async def disconnect(self, code):
        if self.couple is None:
            return
        await self.broadcast("presence.leave", {"user": self.user.pk})
        await self.channel_layer.group_discard(self.couple.group_name, self.channel_name)
        await self.channel_layer.group_discard(self.user_group, self.channel_name)

    @property
    def user_group(self) -> str:
        return f"user.{self.user.pk}"

    async def receive(self, text_data=None, bytes_data=None):
        try:
            frame = json.loads(text_data or "{}")
        except json.JSONDecodeError:
            return
        handler = get_handler(frame.get("type", ""))
        if handler is None:
            return
        await handler(self, frame.get("payload") or {})

    # --- outbound ---------------------------------------------------------
    async def broadcast(self, kind: str, payload: dict, include_self: bool = True) -> None:
        await self.channel_layer.group_send(
            self.couple.group_name,
            {"type": "room.event", "kind": kind, "payload": payload,
             "sender": None if include_self else self.channel_name},
        )

    async def send_event(self, kind: str, payload: dict) -> None:
        await self.send(text_data=json.dumps({"type": kind, "payload": payload}))

    async def room_event(self, message):
        if message.get("sender") == self.channel_name:
            return
        await self.send_event(message["kind"], message["payload"])

    async def match_state(self, message):
        """Fan-out target used by games.core.services.broadcast_state."""
        await self.send_event("match.state", message["payload"])

    # --- bootstrap --------------------------------------------------------
    @database_sync_to_async
    def _bootstrap(self) -> dict:
        from .models import Message

        messages = list(
            Message.objects.filter(couple=self.couple)
            .select_related("author")
            .prefetch_related("reactions")
            .order_by("-created_at")[:60]
        )
        live = Match.objects.for_couple(self.couple).live()
        return {
            "you": self.user.pk,
            "couple": self.couple.pk,
            # A member whose partner hasn't joined yet still connects here (they
            # are the couple's sole member). These two fields let the UI show a
            # "share your code / waiting for your partner" state and keep
            # game-start disabled until the duo is complete — matching the
            # friendly error create_match raises server-side.
            "complete": self.couple.is_complete(),
            "invite_code": self.couple.invite_code,
            "members": [
                {"id": u.pk, "name": u.short_name, "mascot": u.mascot_skin,
                 "style": u.mascot_style, "ink": u.ink}
                for u in self.couple.members()
            ],
            "messages": [m.serialize() for m in reversed(messages)],
            "matches": [state_for(m, self.user) for m in live],
        }
