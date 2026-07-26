"""Two browsers, one room: does what one player does reach the other?

These are the tests behind the owner's "actions don't always sync" report.
Each test wires up a complete couple, opens one `RoomConsumer` per person, and
drives a real message through the socket path
(`receive` -> handler -> apply_action -> broadcast) — no mocks on the wire.
"""
from __future__ import annotations

import json

import pytest
from channels.db import database_sync_to_async

from apps.games.core.services import create_match
from tests.support import (
    acreate_complete_couple,
    connect,
    drain,
    recv_until,
    room_communicator,
)

pytestmark = pytest.mark.django_db(transaction=True)


async def _two_rooms(a, b):
    comm_a, comm_b = room_communicator(a), room_communicator(b)
    await connect(comm_a)
    await connect(comm_b)
    # Clear the room.ready + presence.join chatter both sockets get on join.
    await drain(comm_a)
    await drain(comm_b)
    return comm_a, comm_b


async def test_chat_message_reaches_the_partner():
    couple, a, b = await acreate_complete_couple()
    comm_a, comm_b = await _two_rooms(a, b)

    await comm_a.send_json_to({"type": "chat.send", "payload": {"body": "coucou toi"}})

    frame = await recv_until(comm_b, "chat.message")
    assert frame["payload"]["body"] == "coucou toi"
    assert frame["payload"]["author"] == a.pk

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_lock_syncs_to_partner_but_hides_the_secret():
    """A numberduel lock must reach the partner (sync) while the secret number
    stays private until reveal (redaction happens once, in public_state)."""
    couple, a, b = await acreate_complete_couple()
    match = await database_sync_to_async(create_match)(couple, a, "numberduel")
    comm_a, comm_b = await _two_rooms(a, b)

    await comm_a.send_json_to(
        {
            "type": "match.action",
            "payload": {"match": match.pk, "action": "lock", "payload": {"value": 42}},
        }
    )

    # The partner learns the lock happened...
    b_state = await recv_until(
        comm_b, "match.state", predicate=lambda p: p["id"] == match.pk
    )
    b_lane = b_state["payload"]["state"]["lanes"][str(a.pk)]
    assert b_lane["locked"] is True
    # ...but never sees the number, and it appears nowhere in their lane view.
    assert b_lane["secret"] is None
    assert "42" not in json.dumps(b_lane)

    # The owner, by contrast, sees their own secret.
    a_state = await recv_until(
        comm_a, "match.state", predicate=lambda p: p["id"] == match.pk
    )
    assert a_state["payload"]["state"]["lanes"][str(a.pk)]["secret"] == 42

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_match_open_announces_a_new_game_to_both_partners():
    """create_match now broadcasts `match.open` on the couple group — the fix
    for a partner never learning about a game until a manual refresh."""
    couple, a, b = await acreate_complete_couple()
    comm_a, comm_b = await _two_rooms(a, b)

    match = await database_sync_to_async(create_match)(couple, a, "pinbreak")

    for comm in (comm_a, comm_b):
        frame = await recv_until(comm, "match.open")
        assert frame["payload"]["id"] == match.pk
        assert frame["payload"]["game"] == "pinbreak"
        assert frame["payload"]["created_by"] == a.pk
        assert frame["payload"]["url"] == f"/room/m/{match.pk}/"

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_incomplete_couple_can_still_open_the_room():
    """A user whose partner hasn't joined is still a member: the socket must
    connect and the bootstrap must advertise the invite so the UI can show a
    'waiting for your partner' state and keep game-start disabled."""
    from tests.support import acreate_solo_couple

    couple, a = await acreate_solo_couple()
    comm = room_communicator(a)
    await connect(comm)

    ready = await recv_until(comm, "room.ready")
    assert ready["payload"]["complete"] is False
    assert ready["payload"]["invite_code"] == couple.invite_code

    await comm.disconnect()


async def test_your_own_arrival_comes_back_to_you():
    """`presence.join` is broadcast to the whole couple group, sender included.

    That is not a bug, but anything acting on it has to check *who* arrived. The
    pairing page did not, so it reloaded on its own connection, reconnected, and
    reloaded again — an endless flicker on the one screen a new player sits and
    waits on. Pinned here because the loop is invisible in any single-client test
    and only shows up as a page that will not sit still.
    """
    from tests.support import acreate_solo_couple

    couple, a = await acreate_solo_couple()
    comm = room_communicator(a)
    await connect(comm)

    joined = await recv_until(comm, "presence.join")
    assert joined["payload"]["user"] == a.pk, "the sender hears their own arrival"

    await comm.disconnect()


async def test_an_incumbent_can_announce_itself_to_a_late_arrival():
    """Nothing on the server tracks who is connected, so whoever connects second
    misses the first one's arrival entirely. `presence.here` is how the incumbent
    answers — without it the waiting bar can never say "they are not here",
    because it can never learn that they are."""
    couple, a, b = await acreate_complete_couple()
    comm_a, comm_b = await _two_rooms(a, b)

    await comm_a.send_json_to({"type": "presence.here", "payload": {}})

    frame = await recv_until(comm_b, "presence.join")
    assert frame["payload"]["user"] == a.pk

    await comm_a.disconnect()
    await comm_b.disconnect()
