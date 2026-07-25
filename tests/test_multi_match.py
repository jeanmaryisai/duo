"""Match routing over the room socket.

A duo may only have one game open at a time (see `test_one_open_match.py`), but
the socket still carries a match id on every frame and still has to route by
it — a finished game and a live one coexist in the same room, and the day the
rule changes the wiring must not be what breaks.

So the second match here is built directly rather than through `create_match`,
which deliberately refuses it. That is the point: this file tests the
*transport*, not the rule.
"""
from __future__ import annotations

import pytest
from channels.db import database_sync_to_async

from apps.games.core.models import Match
from apps.games.core.services import create_match
from tests.support import (
    acreate_complete_couple,
    connect,
    drain,
    expect_silence,
    recv_until,
    room_communicator,
)

pytestmark = pytest.mark.django_db(transaction=True)


@database_sync_to_async
def _lane_locked(match_id: int, owner_id: int) -> bool:
    match = Match.objects.get(pk=match_id)
    return match.state["lanes"][str(owner_id)]["locked"]


@database_sync_to_async
def _second_match(couple, user):
    """A sibling match, made without the one-at-a-time check."""
    from apps.games.core.registry import registry

    spec = registry.get("numberduel")
    engine = spec.engine()
    match = Match(couple=couple, game=spec.slug, mode=spec.default_mode,
                  config=engine.default_config(spec.modes[0]), created_by=user)
    match.state = engine.initial_state(match)
    match.save()
    return match


async def test_action_on_one_match_touches_only_that_match():
    couple, a, b = await acreate_complete_couple()
    match_a = await database_sync_to_async(create_match)(couple, a, "numberduel")
    match_b = await _second_match(couple, a)

    comm_a, comm_b = room_communicator(a), room_communicator(b)
    await connect(comm_a)
    await connect(comm_b)
    await drain(comm_a)
    await drain(comm_b)

    # Lock a secret in match A only.
    await comm_a.send_json_to(
        {
            "type": "match.action",
            "payload": {"match": match_a.pk, "action": "lock", "payload": {"value": 7}},
        }
    )

    # Each socket receives exactly one match.state, and it belongs to match A.
    for comm in (comm_a, comm_b):
        state = await recv_until(comm, "match.state")
        assert state["payload"]["id"] == match_a.pk
        # No second match.state (which a cross-wired match B would produce).
        await expect_silence(comm)

    # Match B's stored state is genuinely untouched.
    assert await _lane_locked(match_a.pk, a.pk) is True
    assert await _lane_locked(match_b.pk, a.pk) is False

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_the_bootstrap_advertises_the_live_match():
    couple, a, b = await acreate_complete_couple()
    match = await database_sync_to_async(create_match)(couple, a, "numberduel")

    comm_a = room_communicator(a)
    await connect(comm_a)
    ready = await recv_until(comm_a, "room.ready")

    assert {m["id"] for m in ready["payload"]["matches"]} == {match.pk}

    await comm_a.disconnect()
