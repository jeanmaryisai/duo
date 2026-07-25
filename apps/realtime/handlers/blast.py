"""Screen blasts.

A blast is a quick reaction that takes over *both* screens for a second or
two — a rain of hearts, a burst of confetti, a shake. Nothing is persisted:
like mascot movement, it is presence rather than history, so it lives on the
wire and nowhere else.

The name is validated against a fixed list, because it selects an animation on
the other person's device.
"""
from time import monotonic

from . import register

BLASTS = {"hearts", "confetti", "storm", "stars", "kiss", "shake"}
#: One blast every 1.2s per person. They are loud by design; a hold-down on the
#: button must not become a strobe on the partner's phone.
BLAST_INTERVAL = 1.2


@register("room.blast")
async def blast(consumer, payload):
    name = payload.get("name")
    if name not in BLASTS:
        return
    now = monotonic()
    if now - consumer.rate.get("room.blast", 0) < BLAST_INTERVAL:
        return
    consumer.rate["room.blast"] = now
    await consumer.broadcast("room.blast", {"user": consumer.user.pk, "name": name})
