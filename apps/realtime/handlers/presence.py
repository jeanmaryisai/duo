from . import register


@register("presence.ping")
async def ping(consumer, payload):
    """Client heartbeat. Answered directly so a partner's tab can tell the
    difference between 'quiet' and 'gone'."""
    await consumer.send_event("presence.pong", {"at": payload.get("at")})


@register("presence.here")
async def here(consumer, payload):
    """Answer a partner's arrival with "so am I".

    Nothing on the server tracks who is connected — presence is a broadcast, not
    a registry — so whoever connects *second* misses the first one's
    `presence.join` and has no way to learn they are already there. The incumbent
    answers, and both sides know. The client sends this exactly once per arrival
    (see `static/js/waiting.js`), or the two of them would announce at each other
    for as long as the page is open.
    """
    await consumer.broadcast("presence.join", {"user": consumer.user.pk})


@register("presence.call")
async def call(consumer, payload):
    """'I'm on the phone with you' flag — this app assumes a real call is
    happening, so the room shows it."""
    await consumer.broadcast("presence.call", {"user": consumer.user.pk, "on": bool(payload.get("on"))})
