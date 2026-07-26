"""The one path an action takes.

Views and websocket consumers both call `apply_action`. It locks the match,
hands the action to the engine, persists the ledger, and pushes the resulting
state to both partners. Nothing else in the codebase writes to Match.state —
the only other writer is `apply_system_result`, used solely by a realtime
game's own server-side settle path for a result no client action can reach.
"""
from __future__ import annotations

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

from apps.couples.permissions import require_membership

from .engine import ActionError, Outcome
from .models import Match, MatchEvent, MatchScore, MatchStatus
from .registry import registry

log = logging.getLogger(__name__)


@transaction.atomic
def create_match(couple, user, game_slug: str, mode: str | None = None, config: dict | None = None) -> Match:
    require_membership(user, couple)
    if not couple.is_complete():
        raise ActionError("Il faut être deux. Envoie ton code d'invitation.")
    # One game at a time. Two half-played matches sitting in a room are two
    # things nobody comes back to; a duo who wants a different game abandons
    # the one they are in, which is a decision rather than a pile.
    open_match = Match.objects.for_couple(couple).live().first()
    if open_match is not None:
        raise ActionError(
            f"Vous avez déjà une partie en cours ({open_match.spec.name}). "
            "Terminez-la ou quittez-la avant d'en lancer une autre."
        )

    spec = registry.get(game_slug)
    mode = mode or spec.default_mode
    game_mode = spec.mode(mode)
    engine = spec.engine()

    merged = engine.default_config(game_mode)
    merged.update(config or {})

    match = Match(couple=couple, game=spec.slug, mode=mode, config=merged, created_by=user)
    match.state = engine.initial_state(match)
    match.save()
    _record(match, user, [_event("match.created", {"game": spec.slug, "mode": mode})])
    # Tell the partner, live, that a new game exists — otherwise the only way
    # they learn about it is a manual refresh, which is the root of both the
    # "actions don't sync" and "can't see multiple games" reports. Fired on
    # commit so a channel-layer hiccup can never roll back the created match.
    transaction.on_commit(lambda: broadcast_match_open(match.pk))
    return match


def mark_live(match_id: int) -> bool:
    """Move a match from SETUP to LIVE. Used by a realtime game whose own
    socket — not a turn-based `match.action` — is what starts play (the
    skyduel arena calls this when both planes are connected). Status only:
    it never touches `Match.state`, so it does not become a second writer
    against invariant #1. The filtered `UPDATE` makes it atomic and
    idempotent — a no-op once the match has left SETUP."""
    updated = (
        Match.objects.filter(pk=match_id, status=MatchStatus.SETUP)
        .update(status=MatchStatus.LIVE)
    )
    return bool(updated)


@transaction.atomic
def apply_action(match_id: int, user, name: str, payload: dict) -> Outcome:
    match = Match.objects.select_for_update().select_related("couple").get(pk=match_id)
    require_membership(user, match.couple)
    if not match.is_open:
        raise ActionError("Cette partie est terminée.")

    engine = match.engine
    outcome = engine.dispatch(match, user, name, payload)

    if match.status == MatchStatus.SETUP and match.state.get("started"):
        match.status = MatchStatus.LIVE
    match.save(update_fields=["state", "status"])

    _record(match, user, outcome.events)

    if outcome.finished:
        _settle(match, engine)

    transaction.on_commit(lambda: broadcast_state(match.pk))
    return outcome


@transaction.atomic
def apply_system_result(match_id: int, score: dict, winner: int | None) -> Outcome:
    """The one path a server-authoritative realtime result takes.

    Mirrors `apply_action` (same row lock, same `is_open` check, same event
    ledger and settle/broadcast tail) but calls `engine.apply_result`
    directly instead of `engine.dispatch`. There is deliberately no
    `user`/`action name` here for a client to spoof: this is only ever called
    from a game's own server-side settle path (e.g.
    `apps.games.skyduel.consumers.ArenaConsumer._settle`), never from a view
    or websocket handler, and `apply_result` is never registered in any
    engine's dispatch table. `MatchEvent.actor` is nullable, so the ledger
    row for a system result simply has no actor.
    """
    match = Match.objects.select_for_update().select_related("couple").get(pk=match_id)
    if not match.is_open:
        raise ActionError("Cette partie est terminée.")

    engine = match.engine
    outcome = engine.apply_result(match, score, winner)

    if match.status == MatchStatus.SETUP and match.state.get("started"):
        match.status = MatchStatus.LIVE
    match.save(update_fields=["state", "status"])

    _record(match, None, outcome.events)

    if outcome.finished:
        _settle(match, engine)

    transaction.on_commit(lambda: broadcast_state(match.pk))
    return outcome


@transaction.atomic
def rematch(match_id: int, user) -> Match:
    """Play that again — same game, same mode, same dials.

    Written to be idempotent on purpose. Both of you are looking at the same
    finished board with the same button on it, so both of you will press it,
    usually within a second of each other. Whoever lands first creates the
    match; the second press finds it and joins, instead of colliding with the
    one-game-at-a-time rule and showing an error to the slower thumb.

    The finished match is left alone. It is the record of what happened.
    """
    old = Match.objects.select_for_update().select_related("couple").get(pk=match_id)
    require_membership(user, old.couple)
    if old.is_open:
        raise ActionError("Cette partie n'est pas terminée.")

    # Same game already running: that is your duo's press, not a conflict.
    live = Match.objects.for_couple(old.couple).live().filter(game=old.game).first()
    if live is not None:
        return live
    return create_match(old.couple, user, old.game, old.mode, dict(old.config))


@transaction.atomic
def abandon_match(match_id: int, user) -> None:
    """Leave a game. It ends for both of you, and it is erased.

    Quitting is a forfeit, not a pause: a match nobody is in is a match nobody
    will finish, and leaving one behind is what would make "one game at a time"
    feel like a lock rather than a rule. The row is deleted outright — its
    events and scores go with it by cascade — so the room comes back clean.
    """
    match = Match.objects.select_for_update().select_related("couple").get(pk=match_id)
    require_membership(user, match.couple)
    couple_id = match.couple_id
    group = match.couple.group_name
    match.delete()
    transaction.on_commit(lambda: _announce_closed(group, match_id, user.pk, couple_id))


def _announce_closed(group: str, match_id: int, by: int, couple_id: int) -> None:
    """Tell both partners the game is gone, so neither is left on a dead page."""
    layer = get_channel_layer()
    if layer is None:  # tests / management commands
        return
    try:
        async_to_sync(layer.group_send)(
            group,
            {"type": "room.event", "kind": "match.closed",
             "payload": {"id": match_id, "by": by}, "sender": None},
        )
    except Exception:  # noqa: BLE001
        log.warning("Could not announce the end of match %s to couple %s", match_id, couple_id)


def _event(kind, payload=None, audience=None):
    from .engine import Event

    return Event(kind=kind, payload=payload or {}, audience=audience)


def _record(match: Match, actor, events) -> None:
    seq = match.next_seq()
    rows = []
    for offset, event in enumerate(events):
        rows.append(
            MatchEvent(
                match=match,
                seq=seq + offset,
                actor=actor,
                kind=event.kind,
                payload=event.payload,
                audience=event.audience,
            )
        )
    MatchEvent.objects.bulk_create(rows)


def _settle(match: Match, engine) -> None:
    results = engine.results(match)
    # A winner is the *single* player who won. A co-operative game reports both
    # partners as winners, and there is no distinguished winner in that case —
    # picking the first row would invent one.
    winners = [r["user_id"] for r in results if r["outcome"] == "win"]
    winner_id = winners[0] if len(winners) == 1 else None
    for result in results:
        MatchScore.objects.update_or_create(
            match=match,
            user_id=result["user_id"],
            defaults={
                "points": result.get("score", 0),
                "outcome": result["outcome"],
                "detail": result.get("detail", {}),
            },
        )
    winner = None
    if winner_id is not None:
        winner = next((u for u in match.couple.members() if u.pk == winner_id), None)
    match.finish(winner=winner)


def state_for(match: Match, user) -> dict:
    """Everything a client needs to render one match, redacted for `user`."""
    engine = match.engine
    events = [
        {
            "seq": e.seq,
            "kind": e.kind,
            "actor": e.actor_id,
            "payload": e.payload,
            "at": e.created_at.isoformat(),
        }
        for e in match.events.all()
        if e.visible_to(user)
    ]
    return {
        "id": match.pk,
        "game": match.game,
        "mode": match.mode,
        "status": match.status,
        "config": match.config,
        "state": engine.public_state(match, user),
        "events": events,
        "you": user.pk,
        "winner": match.winner_id,
    }


def broadcast_state(match_id: int) -> None:
    """Push a per-viewer state to each partner. Redaction happens per user, so
    we cannot send one shared payload to the group."""
    match = Match.objects.select_related("couple").get(pk=match_id)
    layer = get_channel_layer()
    if layer is None:  # tests / management commands
        return
    for member in match.couple.members():
        try:
            async_to_sync(layer.group_send)(
                f"user.{member.pk}",
                {"type": "match.state", "payload": state_for(match, member)},
            )
        except Exception:  # noqa: BLE001
            # A broken channel layer must never roll back a completed move;
            # the client re-syncs on its next reconnect.
            log.warning("Could not push match %s to user %s", match_id, member.pk)


def broadcast_match_open(match_id: int) -> None:
    """Announce a freshly created match on the shared couple group.

    Unlike `broadcast_state`, this carries no redacted per-viewer state — just
    a summary both partners may see — so one message to `couple.{pk}` is
    correct and cheap. The room clients turn it into a live "new game" card
    without waiting for a refresh. Exceptions are swallowed for the same
    reason `broadcast_state` swallows them: the match is already committed and
    must not be undone because its announcement could not be delivered."""
    match = Match.objects.select_related("couple", "created_by").get(pk=match_id)
    layer = get_channel_layer()
    if layer is None:  # tests / management commands
        return
    payload = {
        "id": match.pk,
        "game": match.game,
        "name": match.spec.name,  # display name, so the card reads "Nombre juste"
        "mode": match.mode,
        "created_by": match.created_by_id,
        "url": f"/room/m/{match.pk}/",
    }
    try:
        async_to_sync(layer.group_send)(
            match.couple.group_name,
            {"type": "room.event", "kind": "match.open", "payload": payload, "sender": None},
        )
    except Exception:  # noqa: BLE001
        log.warning("Could not announce match %s to couple %s", match_id, match.couple_id)
