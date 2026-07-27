from channels.db import database_sync_to_async

from apps.games.core.engine import ActionError
from apps.games.core.services import apply_action

from . import register


@database_sync_to_async
def _apply(match_id, user, action, payload):
    apply_action(match_id, user, action, payload)


@register("match.action")
async def action(consumer, payload):
    """Single entry point for every turn-based game. The engine decides what
    the action means; the consumer stays game-agnostic."""
    match_id = payload.get("match")
    if not match_id:
        return
    try:
        await _apply(int(match_id), consumer.user, payload.get("action", ""), payload.get("payload", {}))
    except ActionError as exc:
        await consumer.send_event("match.error", {"match": match_id, "message": str(exc)})
    # Same last resort as the HTTP fallback in games/core/views.py: an engine
    # bug becomes a message on the player's screen instead of a dead socket.
    except Exception:
        await consumer.send_event("match.error", {"match": match_id, "message": "Action refusée."})
