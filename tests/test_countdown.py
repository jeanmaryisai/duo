"""The standing start.

Every other socket test runs with `SIM_COUNTDOWN = 0`, because three real
seconds on the front of each one buys nothing. So the countdown itself is
checked here, once, with the setting put back — and with a one-second count so
the test costs a second rather than three.
"""
from __future__ import annotations

import pytest
from channels.db import database_sync_to_async

from apps.games.core.services import create_match
from tests.support import (
    acreate_complete_couple,
    connect,
    race_communicator,
    recv_until,
)

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.mark.django_db(transaction=True)
async def test_both_drivers_are_counted_down_before_the_loop_starts(settings):
    settings.SIM_COUNTDOWN = 1
    couple, a, b = await acreate_complete_couple()
    match = await database_sync_to_async(create_match)(couple, a, "racer", "sprint")

    comm_a = race_communicator(a, match.pk)
    comm_b = race_communicator(b, match.pk)
    await connect(comm_a)
    await connect(comm_b)

    # Both screens get the same number, from the server. A countdown each
    # browser ran for itself would drift apart before it reached one.
    for comm in (comm_a, comm_b):
        frame = await recv_until(comm, "race.countdown", timeout=5)
        assert frame["payload"]["in"] == 1

    for comm in (comm_a, comm_b):
        go = await recv_until(comm, "race.countdown",
                              predicate=lambda p: p.get("in") == 0, timeout=5)
        assert go["payload"]["in"] == 0

    # …and the race is really running afterwards.
    tick = await recv_until(comm_a, "race.tick", timeout=5)
    assert tick["payload"]["line"]

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_a_board_is_on_screen_behind_the_countdown(settings):
    """The kickoff snapshot goes out *before* the count, so both players look at
    the circuit while they wait rather than at a black box with a number on it."""
    settings.SIM_COUNTDOWN = 1
    couple, a, b = await acreate_complete_couple()
    match = await database_sync_to_async(create_match)(couple, a, "racer", "sprint")

    comm_a = race_communicator(a, match.pk)
    comm_b = race_communicator(b, match.pk)
    await connect(comm_a)
    await connect(comm_b)

    kickoff = await recv_until(comm_a, "race.tick", timeout=5)
    assert kickoff["payload"].get("kickoff") is True
    assert kickoff["payload"]["line"], "nothing to draw behind the number"

    await comm_a.disconnect()
    await comm_b.disconnect()


async def test_a_reconnecting_partner_does_not_restart_the_count(settings):
    """A pause is not a new race. Counting again on every reconnect would hand
    whoever stayed a free three seconds of nothing happening, over and over."""
    settings.SIM_COUNTDOWN = 1
    couple, a, b = await acreate_complete_couple()
    match = await database_sync_to_async(create_match)(couple, a, "racer", "sprint")

    comm_a = race_communicator(a, match.pk)
    comm_b = race_communicator(b, match.pk)
    await connect(comm_a)
    await connect(comm_b)
    await recv_until(comm_a, "race.tick", predicate=lambda p: not p.get("kickoff"),
                     timeout=6)

    await comm_b.disconnect()
    comm_b = race_communicator(b, match.pk)
    await connect(comm_b)

    # Straight back to ticks; no second count.
    frame = await recv_until(comm_b, "race.tick", timeout=6)
    assert frame["payload"]["line"]

    await comm_a.disconnect()
    await comm_b.disconnect()
