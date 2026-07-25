"""Mascot channel.

Nothing here is persisted. The client owns the animation; the server only
relays intent — where a mascot is heading, which gesture it is playing, and
whether it wants to meet the other mascot in the middle of the screen. A
meeting needs both sides, so an invite has to be accepted before the two
clients play the paired animation.
"""
from time import monotonic

from . import register

# Must stay in step with GESTURES in static/js/mascot.js — a name the sprite
# engine can play but the server rejects is a gesture that silently does
# nothing on the partner's screen.
GESTURES = {"wave", "hug", "poke", "spin", "sulk", "dance", "heart", "sleep", "cry", "highfive"}
DUETS = {"hug", "dance", "highfive"}
MOVE_INTERVAL = 0.05  # 20 updates/sec is plenty for a walking mascot


@register("mascot.move")
async def move(consumer, payload):
    now = monotonic()
    if now - consumer.rate.get("mascot.move", 0) < MOVE_INTERVAL:
        return
    consumer.rate["mascot.move"] = now
    try:
        x = min(1.0, max(0.0, float(payload.get("x", 0.5))))
        y = min(1.0, max(0.0, float(payload.get("y", 0.5))))
    except (TypeError, ValueError):
        return
    await consumer.broadcast(
        "mascot.move",
        {"user": consumer.user.pk, "x": x, "y": y, "facing": 1 if payload.get("facing") != -1 else -1},
        include_self=False,
    )


@register("mascot.gesture")
async def gesture(consumer, payload):
    name = payload.get("name")
    if name not in GESTURES:
        return
    await consumer.broadcast(
        "mascot.gesture",
        {"user": consumer.user.pk, "name": name},
        include_self=False,
    )


@register("mascot.invite")
async def invite(consumer, payload):
    """Ask the partner's mascot to meet in the middle for a paired animation."""
    name = payload.get("name")
    if name not in DUETS:
        return
    await consumer.broadcast("mascot.invite", {"from": consumer.user.pk, "name": name},
                             include_self=False)


@register("mascot.accept")
async def accept(consumer, payload):
    name = payload.get("name")
    if name not in DUETS:
        return
    # Both clients start the duet on the same broadcast, so the two halves of
    # the animation stay in step without either side being authoritative.
    await consumer.broadcast("mascot.duet", {"name": name, "with": consumer.user.pk})
