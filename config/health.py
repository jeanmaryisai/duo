"""`/healthz` — is this container actually able to serve a game?

The compose healthcheck can only open a TCP socket against Daphne, which proves
the process is alive and nothing else. A container that is listening but cannot
reach Postgres serves 500s, and one that cannot reach Redis serves pages where
every live game hangs on "En attente de ton duo" forever — both look perfectly
healthy from the outside.

So this touches both, cheaply, and says which one is wrong. It is exempt from
the login there isn't and from the session there is: a health probe must not
mint a player row on every poll.
"""
from __future__ import annotations

import json

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import connection
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt


def _database() -> str | None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        cursor.fetchone()
    return None


def _channel_layer() -> str | None:
    layer = get_channel_layer()
    if layer is None:
        return "no channel layer configured"
    # A real round trip, because channels-redis connects lazily and anything
    # cheaper than talking to the server can pass while it is unreachable.
    # Join-then-leave rather than `send`: it costs the same trip and leaves
    # nothing behind, where a send would drop a message on a channel nobody
    # reads and let it sit there until it expired.
    async_to_sync(layer.group_add)("healthz", "healthz.probe")
    async_to_sync(layer.group_discard)("healthz", "healthz.probe")
    return None


@csrf_exempt
def healthz(request):
    # Resolved here rather than in a module-level table: a table built at import
    # time captures the function objects, so a test that replaces one of them is
    # replacing something nobody calls.
    failures = {}
    for name, check in (("database", _database), ("channels", _channel_layer)):
        try:
            problem = check()
        except Exception as exc:
            problem = f"{type(exc).__name__}: {exc}"
        if problem:
            failures[name] = problem

    body = {"ok": not failures, **({"failing": failures} if failures else {})}
    return HttpResponse(
        json.dumps(body),
        content_type="application/json",
        status=200 if not failures else 503,
    )
