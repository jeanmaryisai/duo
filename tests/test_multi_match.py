"""Two games at once for one couple — the "can't run multiple sessions" report.

Nothing at the model level forbids concurrent matches; the risk is in the
realtime path cross-wiring them. This proves an action on match A produces a
`match.state` only for match A (routed by `state.id`), while match B is left
completely untouched.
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


async def test_action_on_one_match_touches_only_that_match():
    couple, a, b = await acreate_complete_couple()
    match_a = await database_sync_to_async(create_match)(couple, a, "numberduel")
    match_b = await database_sync_to_async(create_match)(couple, a, "numberduel")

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


async def test_both_matches_are_live_for_the_couple_at_once():
    """The bootstrap advertises every live match, so two games really do coexist
    for the same couple rather than one replacing the other."""
    couple, a, b = await acreate_complete_couple()
    match_a = await database_sync_to_async(create_match)(couple, a, "numberduel")
    match_b = await database_sync_to_async(create_match)(couple, b, "pinbreak")

    comm_a = room_communicator(a)
    await connect(comm_a)
    ready = await recv_until(comm_a, "room.ready")

    ids = {m["id"] for m in ready["payload"]["matches"]}
    assert {match_a.pk, match_b.pk} <= ids

    await comm_a.disconnect()
