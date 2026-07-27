"""Session players, in place of authentication.

duo has no login. The first time a browser asks for anything, it gets a player
row and the id is kept in the Django session; from then on that session *is*
that player. Both middlewares below attach it as `request.user` /
`scope["user"]`, so every view, consumer and template keeps reading the same
name it always did — the difference is that nobody ever proves who they are.

Access control lives entirely in room membership: you can only see a room you
joined with its code (`apps.couples.permissions.require_membership`).
"""
from __future__ import annotations

from channels.db import database_sync_to_async
from django.utils.functional import SimpleLazyObject

SESSION_KEY = "player_id"


def get_or_create_player(session):
    """Return the session's player, creating one on first contact.

    Kept lazy by the callers: a request for a static file should not mint a
    player row just by existing.
    """
    from .models import User, random_display_name

    player_id = session.get(SESSION_KEY)
    if player_id:
        player = User.objects.filter(pk=player_id).first()
        if player is not None:
            return player
        # Stale id — the database was reset under a browser that still holds
        # the old session. Fall through and issue a fresh player.

    player = User.objects.create(display_name=random_display_name())
    session[SESSION_KEY] = player.pk
    session.modified = True
    return player


class PlayerMiddleware:
    """HTTP: put the session's player on `request.user`."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.user = SimpleLazyObject(lambda: get_or_create_player(request.session))
        return self.get_response(request)


class PlayerAuthMiddleware:
    """Channels: the websocket equivalent, reading the same session.

    Wraps an ASGI app the way `AuthMiddlewareStack` used to. `SessionMiddleware`
    must already have run (see `config/asgi.py`), which is what puts the
    session on the scope.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        session = scope.get("session")
        if session is not None:
            scope = dict(scope)
            scope["user"] = await database_sync_to_async(get_or_create_player)(session)
        return await self.app(scope, receive, send)


# Capitalised like a class on purpose: it is a drop-in replacement for
# Channels' own `AuthMiddlewareStack`, and matching its name is the point.
def PlayerAuthMiddlewareStack(app):
    """Drop-in replacement for `AuthMiddlewareStack`."""
    from channels.sessions import SessionMiddlewareStack

    return SessionMiddlewareStack(PlayerAuthMiddleware(app))
