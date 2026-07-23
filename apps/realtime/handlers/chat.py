from channels.db import database_sync_to_async

from apps.realtime.models import Message, Reaction

from . import register

MAX_LENGTH = 2000
ALLOWED_EMOJI = {"❤️", "😂", "🥺", "🔥", "👏", "😭", "😘", "🤨", "🎉", "💀"}


@database_sync_to_async
def _store(couple, user, kind, body):
    return Message.objects.create(couple=couple, author=user, kind=kind, body=body).serialize()


@database_sync_to_async
def _toggle_reaction(message_id, user, emoji, couple):
    message = Message.objects.filter(pk=message_id, couple=couple).first()
    if message is None:
        return None
    reaction, created = Reaction.objects.get_or_create(message=message, user=user, emoji=emoji)
    if not created:
        reaction.delete()
    return message.serialize()


@register("chat.send")
async def send(consumer, payload):
    body = (payload.get("body") or "").strip()
    if not body:
        return
    kind = Message.Kind.EMOTE if payload.get("kind") == "emote" else Message.Kind.TEXT
    data = await _store(consumer.couple, consumer.user, kind, body[:MAX_LENGTH])
    await consumer.broadcast("chat.message", data)


@register("chat.react")
async def react(consumer, payload):
    emoji = payload.get("emoji")
    if emoji not in ALLOWED_EMOJI:
        return
    data = await _toggle_reaction(payload.get("message"), consumer.user, emoji, consumer.couple)
    if data:
        await consumer.broadcast("chat.message", data)


@register("chat.typing")
async def typing(consumer, payload):
    await consumer.broadcast("chat.typing", {"user": consumer.user.pk, "on": bool(payload.get("on"))},
                             include_self=False)
