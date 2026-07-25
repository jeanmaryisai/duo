"""The race, driven over its real websocket.

The race is the second game to run on the shared realtime harness
(`apps.games.core.realtime`), so this is also the test that the harness is
genuinely reusable and not skyduel-shaped: a lone driver waits, two drivers
start the simulation, and a finished race settles through
`apply_system_result` rather than through anything a client could send.
"""
from __future__ import annotations

import asyncio

import pytest
from channels.db import database_sync_to_async

from apps.games.core.services import create_match
from apps.games.racer import consumers as racer_consumers
from tests.support import (
    acreate_complete_couple,
    acreate_solo_couple,
    connect,
    match_status,
    match_winner_id,
    race_communicator,
    recv_until,
    score_count,
)

pytestmark = pytest.mark.django_db(transaction=True)


async def _race(couple, host):
    return await database_sync_to_async(create_match)(couple, host, "racer", "sprint")


async def _first_result(*comms):
    """Whichever driver's socket delivers `race.result` first — the other may be
    cut off when the session is dropped. The authoritative result reaches both
    on the room socket as `match.state`."""
    async def _try(comm):
        try:
            return await recv_until(comm, "race.result", timeout=3)
        except Exception:  # noqa: BLE001
            return None

    for frame in await asyncio.gather(*(_try(c) for c in comms)):
        if frame is not None:
            return frame
    return None


async def test_a_lone_driver_is_told_to_wait():
    couple, a, b = await acreate_complete_couple()
    match = await _race(couple, a)

    comm = race_communicator(a, match.pk)
    await connect(comm)

    assert (await comm.receive_json_from(timeout=5))["type"] == "race.hello"
    assert (await comm.receive_json_from(timeout=5))["type"] == "race.waiting"

    await comm.disconnect()


async def test_two_drivers_start_the_race_and_the_result_settles():
    couple, a, b = await acreate_complete_couple()
    match = await _race(couple, a)

    comm_a = race_communicator(a, match.pk)
    comm_b = race_communicator(b, match.pk)
    await connect(comm_a)
    await connect(comm_b)

    first = await recv_until(comm_a, "race.tick", timeout=5)
    assert first["payload"]["line"], "the client needs the circuit to draw"
    assert await match_status(match.pk) == "live"

    # The clock has to actually advance, or the loop is not running.
    t1 = first["payload"]["t"]
    later = await recv_until(comm_a, "race.tick", predicate=lambda p: p.get("t", 0) > t1)
    assert later["payload"]["t"] > t1

    # Force a decided race: put A on the last lap and let the loop notice.
    session = racer_consumers.manager._sessions[match.pk]
    session.sim.cars[a.pk].lap = session.sim.laps

    result = await _first_result(comm_a, comm_b)
    assert result is not None, "no race.result reached either driver"
    assert result["payload"]["winner"] == a.pk

    # …and it settled through apply_system_result, not through a client action.
    assert await match_status(match.pk) == "finished"
    assert await match_winner_id(match.pk) == a.pk
    assert await score_count(match.pk) == 2

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_a_stranger_cannot_open_the_race_socket():
    """The circuit is behind the same membership check as everything else."""
    couple, a, b = await acreate_complete_couple()
    _, stranger = await acreate_solo_couple()
    match = await _race(couple, a)

    comm = race_communicator(stranger, match.pk)
    connected, code = await comm.connect(timeout=5)
    assert connected is False
    assert code == 4403


async def test_a_driver_leaving_pauses_the_race_and_warns_the_other():
    couple, a, b = await acreate_complete_couple()
    match = await _race(couple, a)

    comm_a = race_communicator(a, match.pk)
    comm_b = race_communicator(b, match.pk)
    await connect(comm_a)
    await connect(comm_b)
    await recv_until(comm_a, "race.tick", timeout=5)

    await comm_b.disconnect()
    warning = await recv_until(comm_a, "race.waiting", timeout=5)
    assert warning["payload"]["reason"] == "partner_left"

    await comm_a.disconnect()
