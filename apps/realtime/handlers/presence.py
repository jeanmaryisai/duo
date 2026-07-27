"""Presence.

Deliberately one handler. There is no registry of who is connected — presence
here is a broadcast and nothing more — and this is the piece that makes that
workable: whoever connects **second** misses the first one's `presence.join` and
would otherwise believe they are alone.

There used to be three more (`presence.ping`/`pong`, `presence.call`) written
against a client that was never built. A handler no browser has ever sent is not
a feature waiting to be finished, it is a message shape nobody is checking.
"""
from . import register


@register("presence.here")
async def here(consumer, payload):
    """Answer a partner's arrival with "so am I".

    The client sends this exactly once per arrival (see `static/js/waiting.js`),
    guarded — or the two of them announce at each other for as long as the page
    is open.
    """
    await consumer.broadcast("presence.join", {"user": consumer.user.pk})
