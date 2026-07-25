"""The aerial duel, driven over its real websocket.

Covers the "skyduel doesn't work" report end to end:
* one pilot alone is told to wait (not left staring at a dead canvas),
* the second pilot connecting starts the sim (both get the kickoff),
* the match transitions SETUP -> LIVE when the arena starts,
* a decided round settles through `apply_system_result` (scores + winner), and
* a pilot leaving mid-duel pauses the sim and warns the survivor.
"""
from __future__ import annotations

import asyncio

import pytest
from channels.db import database_sync_to_async

from apps.games.core.services import create_match
from apps.games.skyduel import arena_manager
from apps.games.skyduel.sim import ROUND_KILLS
from tests.support import (
    acreate_complete_couple,
    arena_communicator,
    connect,
    match_status,
    match_winner_id,
    recv_until,
    score_count,
)

pytestmark = pytest.mark.django_db(transaction=True)


async def _skyduel(couple, host):
    return await database_sync_to_async(create_match)(couple, host, "skyduel")


async def _first_result(*comms):
    """Whichever pilot's socket delivers `arena.result` first (the first one
    the settle path reaches always gets it; the other may be cut off when the
    session is dropped — the authoritative result reaches both on the room
    socket as match.state)."""
    async def _try(comm):
        try:
            return await recv_until(comm, "arena.result", timeout=3)
        except Exception:  # noqa: BLE001
            return None

    for frame in await asyncio.gather(*(_try(c) for c in comms)):
        if frame is not None:
            return frame
    return None


async def test_lone_pilot_is_told_to_wait():
    couple, a, b = await acreate_complete_couple()
    match = await _skyduel(couple, a)

    comm = arena_communicator(a, match.pk)
    await connect(comm)

    assert (await comm.receive_json_from(timeout=5))["type"] == "arena.hello"
    assert (await comm.receive_json_from(timeout=5))["type"] == "arena.waiting"

    await comm.disconnect()


async def test_two_pilots_start_the_sim_and_the_result_settles():
    couple, a, b = await acreate_complete_couple()
    match = await _skyduel(couple, a)

    comm_a = arena_communicator(a, match.pk)
    await connect(comm_a)
    assert (await comm_a.receive_json_from(timeout=5))["type"] == "arena.hello"
    assert (await comm_a.receive_json_from(timeout=5))["type"] == "arena.waiting"

    comm_b = arena_communicator(b, match.pk)
    await connect(comm_b)
    assert (await comm_b.receive_json_from(timeout=5))["type"] == "arena.hello"

    # The second pilot connecting starts the sim: both receive kickoff snapshots.
    a_tick = await recv_until(comm_a, "arena.tick")
    b_tick = await recv_until(comm_b, "arena.tick")
    assert "planes" in a_tick["payload"]
    assert "planes" in b_tick["payload"]

    # SETUP -> LIVE happened when the arena started (status only; the arena is
    # authoritative, no turn-based `ready` action was sent).
    assert await match_status(match.pk) == "live"

    # Feed intent and prove the clock advances — the sim is genuinely running.
    await comm_a.send_json_to({"type": "arena.input", "payload": {"turn": 1, "thrust": 1}})
    await comm_b.send_json_to({"type": "arena.input", "payload": {"turn": -1, "thrust": 1}})
    t1 = a_tick["payload"]["t"]
    t2_frame = await recv_until(comm_a, "arena.tick", predicate=lambda p: p.get("t", 0) > t1)
    assert t2_frame["payload"]["t"] > t1

    # Force a decided round: hand A the winning tally and let the loop detect it.
    session = arena_manager.manager._sessions[match.pk]
    session.arena.planes[b.pk].kills = 0
    session.arena.planes[a.pk].kills = ROUND_KILLS

    result = await _first_result(comm_a, comm_b)
    assert result is not None, "no arena.result reached either pilot"
    assert result["payload"]["winner"] == a.pk

    # The authoritative result settled through apply_system_result.
    assert await match_status(match.pk) == "finished"
    assert await match_winner_id(match.pk) == a.pk
    assert await score_count(match.pk) == 2

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_partner_leaving_pauses_and_warns_the_survivor():
    couple, a, b = await acreate_complete_couple()
    match = await _skyduel(couple, a)

    comm_a = arena_communicator(a, match.pk)
    await connect(comm_a)
    comm_b = arena_communicator(b, match.pk)
    await connect(comm_b)

    await recv_until(comm_a, "arena.tick")  # sim is running with both present

    await comm_b.disconnect()

    warning = await recv_until(comm_a, "arena.waiting")
    assert warning["payload"]["reason"] == "partner_left"

    await comm_a.disconnect()
