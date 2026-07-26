"""Disques: the board must be closed, the gap must be passable, and a disc
sitting half in the wall must not count as having crossed.

The physics is the risk here — a leak in the cushions or a disc that tunnels
through the middle wall would only show up mid-game — so most of this is about
containment and about what "in the other camp" means.
"""
from __future__ import annotations

import math

import pytest

from apps.games.discs import board as physics
from apps.games.discs.board import Board


def settle(discs, table, seconds: float = 6.0) -> list:
    """Run a loose set of discs on a table until everything stops.

    The physics used to be exercised through a `simulate()` that produced replay
    frames for a turn. The board is live now and there are no frames, so this
    drives the very same `advance` the running game does — which is the point:
    every containment guarantee below is asserted against the code that actually
    moves the discs, not against a second copy kept for the tests.
    """
    events: list = []
    time = 0.0
    while time < seconds and any(d.moving() for d in discs):
        physics.advance(discs, table, physics.STEP, events)
        time += physics.STEP
    return events


def make_board(discs: int = 3, layout: str = "classique", seconds: float = 210.0) -> Board:
    return Board([1, 2], bottom=1, per_player=discs, layout_name=layout, seconds=seconds)


def rest(board: Board, seconds: float = 8.0) -> None:
    """Step until the table is quiet again, or give up.

    Always steps *before* checking. A queued flick is consumed by `step`, so a
    loop that asked "is anything moving?" first would return having never taken
    the shot — which is exactly how this helper was wrong the first time.
    """
    for tick in range(int(seconds * 40)):
        board.step(1 / 40)
        if board.finished:
            return
        if tick > 3 and not any(d.moving() for d in board.discs):
            return


# --- geometry ---------------------------------------------------------------
def test_everyone_starts_in_their_own_camp():
    discs = physics.starting_discs(4)
    for disc in discs:
        assert physics.camp_of(disc) == disc.owner, "nobody starts already scored"


def test_a_disc_straddling_the_wall_is_in_neither_camp():
    """A half-way disc must not score — otherwise the wall has a soft edge."""
    disc = physics.Disc(id=0, owner=physics.BOTTOM, x=300, y=physics.WALL_Y)
    assert physics.camp_of(disc) is None


def test_the_gap_is_wider_than_a_disc():
    assert physics.GAP_HALF * 2 > physics.DISC_R * 2 + 20


LAYOUTS = ("classique", "couloir", "atelier", "nu")


# --- the furniture ----------------------------------------------------------
@pytest.mark.parametrize("name", LAYOUTS)
def test_every_layout_is_symmetric_about_the_wall(name):
    """You shoot from opposite ends, so an asymmetric board hands one of you an
    easier game. Every obstacle must have a partner mirrored across the wall."""
    table = physics.layout(name)
    mirror_y = lambda y: physics.H - y  # noqa: E731

    pegs = {(round(p.x, 3), round(p.y, 3), p.r, p.kick) for p in table.pegs}
    assert pegs == {(round(p.x, 3), round(mirror_y(p.y), 3), p.r, p.kick) for p in table.pegs}

    bars = {(round(b.x, 3), round(b.y, 3), b.w, b.h) for b in table.bars}
    assert bars == {(round(b.x, 3), round(mirror_y(b.y), 3), b.w, b.h) for b in table.bars}

    sand = {(round(s.x, 3), round(s.y, 3), s.r) for s in table.sand}
    assert sand == {(round(s.x, 3), round(mirror_y(s.y), 3), s.r) for s in table.sand}

    ends = {frozenset({(round(s.x1, 3), round(s.y1, 3)), (round(s.x2, 3), round(s.y2, 3))})
            for s in table.slants}
    assert ends == {frozenset({(round(s.x1, 3), round(mirror_y(s.y1), 3)),
                               (round(s.x2, 3), round(mirror_y(s.y2), 3))})
                    for s in table.slants}


@pytest.mark.parametrize("name", LAYOUTS)
def test_the_starting_rows_are_clear_of_furniture(name):
    """Checked against the *rows*, not against the columns for some particular
    number of discs — how many you each get is a dial, so "clear for four" would
    silently stop being true at three or six. An obstacle overlapping a disc at
    setup makes the most obvious first shot bounce straight back."""
    table = physics.layout(name)
    rows = [d.y for d in physics.starting_discs(2)]
    for row in rows:
        for peg in table.pegs:
            assert abs(peg.y - row) > physics.DISC_R + peg.r, f"peg in the row at y={row}"
        for bar in table.bars:
            assert abs(bar.y - row) > bar.hh + physics.DISC_R, f"bar in the row at y={row}"
        for slant in table.slants:
            near = min(slant.y1, slant.y2), max(slant.y1, slant.y2)
            clear = physics.DISC_R + slant.t / 2
            assert not (near[0] - clear < row < near[1] + clear), f"slant in the row at y={row}"


@pytest.mark.parametrize("name", LAYOUTS)
def test_nothing_narrows_the_opening(name):
    """Obstacles near the wall must add ways to reach the gap, never remove the
    only one. Anything overlapping the gap's span within a disc's width of the
    wall would be doing the latter."""
    table = physics.layout(name)
    left, right = physics.W / 2 - physics.GAP_HALF, physics.W / 2 + physics.GAP_HALF
    approach = physics.DISC_R * 3

    def in_the_mouth(x, y, pad):
        return (abs(y - physics.WALL_Y) < physics.WALL_H / 2 + approach
                and left - pad < x < right + pad)

    for peg in table.pegs:
        assert not in_the_mouth(peg.x, peg.y, peg.r)
    for bar in table.bars:
        for x in (bar.x - bar.hw, bar.x + bar.hw):
            assert not in_the_mouth(x, bar.y, physics.DISC_R)
    for slant in table.slants:
        for x, y in ((slant.x1, slant.y1), (slant.x2, slant.y2)):
            assert not in_the_mouth(x, y, slant.t / 2)


def test_the_atelier_is_the_complicated_one():
    table = physics.layout("atelier")
    assert table.bars and table.slants and table.sand
    assert any(p.live for p in table.pegs), "and it has live bumpers"


def test_sand_takes_the_speed_out_of_a_disc():
    """Rolled along the bottom camp, well clear of every cushion and the wall,
    so what is being measured is the drag and not a bounce."""
    def travel(sand):
        disc = physics.Disc(id=0, owner=physics.BOTTOM, x=100.0, y=700.0)
        physics.launch(disc, 0.0, 0.35)               # straight across
        settle([disc], physics.Table(sand=sand))
        return disc.x - 100.0

    through = travel([physics.Sand(300.0, 700.0, 60.0)])
    clear = travel([])
    assert 0 < through < clear * 0.75, f"{through:.0f} vs {clear:.0f} units"


def test_a_bumper_gives_back_more_than_it_took():
    def rebound(kick):
        peg = physics.Peg(300.0, 300.0, 13.0, kick=kick)
        # Placed just in contact, moving into it: the reflection is the thing
        # under test, not the approach.
        disc = physics.Disc(id=0, owner=physics.BOTTOM,
                            x=300.0, y=300.0 + physics.DISC_R + peg.r - 2)
        disc.vx, disc.vy = 0.0, -400.0
        physics._bounce_pegs(disc, [peg], [])
        return math.hypot(disc.vx, disc.vy)

    assert rebound(physics.BUMPER_KICK) > rebound(1.0) > 0


def test_a_bumper_can_never_launch_a_disc_past_the_speed_limit():
    """The clamp is what stops a chain of bumpers from putting a disc above the
    speed the step size can contain — at which point it passes through walls."""
    disc = physics.Disc(id=0, owner=physics.BOTTOM, x=300.0, y=400.0)
    disc.vx, disc.vy = 0.0, -physics.MAX_LAUNCH
    for _ in range(12):
        disc.y = 300.0 + 13.0 + physics.DISC_R - 1
        disc.vy = -abs(disc.vy)
        physics._bounce_pegs(disc, [physics.Peg(300.0, 300.0, 13.0,
                                                kick=physics.BUMPER_KICK)], [])
    assert math.hypot(disc.vx, disc.vy) <= physics.MAX_SPEED + 1e-6


def test_a_slant_sends_a_disc_sideways():
    """The point of a diagonal: it redirects, where a peg and a cushion can only
    reflect about an axis or a radius."""
    slant = physics.Slant(240.0, 340.0, 360.0, 380.0)
    cx, cy = slant.closest(312.0, 385.0)
    assert math.hypot(312.0 - cx, 385.0 - cy) < physics.DISC_R + slant.t / 2, "in contact"

    disc = physics.Disc(id=0, owner=physics.BOTTOM, x=312.0, y=385.0)
    disc.vx, disc.vy = 0.0, -600.0                    # straight up
    physics._bounce_slants(disc, [slant], [])
    assert abs(disc.vx) > 100.0, "a vertical shot leaves the diagonal with sideways speed"


# --- containment ------------------------------------------------------------
@pytest.mark.parametrize("name", LAYOUTS)
@pytest.mark.parametrize("angle", [a * math.pi / 6 for a in range(12)])
def test_nothing_ever_leaves_the_table(angle, name):
    discs = physics.starting_discs(4)
    physics.launch(discs[0], angle, 1.0)
    physics.launch(discs[1], angle + 1.0, 1.0)
    settle(discs, physics.layout(name))

    for disc in discs:
        assert physics.EDGE - 1 <= disc.x <= physics.W - physics.EDGE + 1
        assert physics.EDGE - 1 <= disc.y <= physics.H - physics.EDGE + 1


@pytest.mark.parametrize("name", LAYOUTS)
def test_no_disc_ends_up_inside_an_obstacle(name):
    """A disc wedged inside a bar or a slant would be stuck there for the rest
    of the game, and the game needs every disc to reach the far camp."""
    table = physics.layout(name)
    discs = physics.starting_discs(4)
    for index, disc in enumerate(discs):
        physics.launch(disc, 0.4 * index - 1.1, 1.0)
    settle(discs, table)

    for disc in discs:
        for bar in table.bars:
            assert (abs(disc.x - bar.x) >= bar.hw + physics.DISC_R - 1
                    or abs(disc.y - bar.y) >= bar.hh + physics.DISC_R - 1)
        for slant in table.slants:
            cx, cy = slant.closest(disc.x, disc.y)
            assert math.hypot(disc.x - cx, disc.y - cy) >= physics.DISC_R + slant.t / 2 - 1


def test_a_disc_fired_at_the_wall_does_not_tunnel_through_it():
    """Straight at a slab, at full power: it must come back, not appear on the
    other side."""
    disc = physics.Disc(id=0, owner=physics.BOTTOM, x=80, y=physics.WALL_Y + 200)
    physics.launch(disc, -math.pi / 2, 1.0)          # straight up
    settle([disc], physics.Table())
    assert physics.camp_of(disc) != physics.TOP


def test_everything_comes_to_rest():
    """Nothing on this table may roll forever. The whole game hangs off it: a
    disc has to be stopped to be flicked, and winning needs yours stopped."""
    discs = physics.starting_discs(4)
    for disc in discs:
        physics.launch(disc, 0.7, 1.0)
    settle(discs, physics.layout(), seconds=6.0)
    assert all(not d.moving() for d in discs)


@pytest.mark.parametrize("name", LAYOUTS)
def test_every_disc_has_a_way_across_on_every_board(name):
    """The load-bearing guarantee: winning needs **all** of your discs across,
    so a starting position with no route at all makes the board unwinnable.

    Swept broadly rather than around the direct line, on purpose. Furniture is
    allowed — encouraged — to make the straight shot fail; what it may never do
    is close every angle from some disc.
    """
    table = physics.layout(name)
    starts = [d.id for d in physics.starting_discs(4) if d.owner == physics.BOTTOM]

    for disc_id in starts:
        routes = 0
        for step in range(28):
            angle = -math.pi * (0.08 + 0.84 * step / 27)   # across the upper half
            for power in (0.55, 0.75, 0.9, 1.0):
                trial = physics.starting_discs(4)
                physics.launch(trial[disc_id], angle, power)
                settle(trial, table)
                if physics.camp_of(trial[disc_id]) == physics.TOP:
                    routes += 1
        assert routes, f"disc {disc_id} has no way across on {name!r}"


def test_the_snapshot_carries_every_disc_with_its_id():
    """The client interpolates by **id**, not by position in the list — a
    snapshot is a list and nothing promises the order will hold."""
    board = make_board(discs=3)
    board.step(1 / 40)
    snap = board.snapshot()
    assert {d["id"] for d in snap["discs"]} == {d.id for d in board.discs}
    assert {"id", "owner", "x", "y", "go"} <= set(snap["discs"][0])


# --- reach ------------------------------------------------------------------
def test_reach_stops_at_the_wall():
    """You may flick anything on your half, whoever owns it, and nothing beyond."""
    discs = physics.starting_discs(3)
    bottom = physics.reachable(discs, physics.BOTTOM)
    top = physics.reachable(discs, physics.TOP)
    assert {d.id for d in bottom} | {d.id for d in top} == {d.id for d in discs}
    assert not ({d.id for d in bottom} & {d.id for d in top}), "a disc reachable by both"
    assert all(d.y >= physics.WALL_Y for d in bottom)


def test_a_disc_in_the_wall_is_still_reachable_by_somebody():
    """`camp_of` may answer None — reach may not, or the round can hang."""
    disc = physics.Disc(id=0, owner=physics.BOTTOM, x=physics.W / 2, y=physics.WALL_Y)
    assert physics.camp_of(disc) is None
    assert physics.side_of(disc) in (physics.BOTTOM, physics.TOP)
    assert len(physics.reachable([disc], physics.BOTTOM)
               + physics.reachable([disc], physics.TOP)) == 1


# --- the live table ---------------------------------------------------------
def test_the_board_moves_the_instant_you_flick():
    """No arming, no waiting. This is the change that turned the game from a
    round into a table: your duo does not have to have done anything."""
    board = make_board(discs=3)
    before = [(d.x, d.y) for d in board.discs]
    board.set_input(1, {"flick": {"disc": 0, "angle": -1.5, "power": 0.8}})
    board.step(1 / 40)
    board.step(1 / 40)
    assert [(d.x, d.y) for d in board.discs] != before
    assert board.shots[1] == 1
    assert board.shots[2] == 0, "nothing was asked of the other player"


def test_both_players_can_flick_in_the_same_breath():
    board = make_board(discs=3)
    board.set_input(1, {"flick": {"disc": 0, "angle": -1.5, "power": 0.8}})
    board.set_input(2, {"flick": {"disc": 3, "angle": 1.5, "power": 0.8}})
    board.step(1 / 40)
    assert board.shots == {1: 1, 2: 1}
    assert sum(1 for d in board.discs if d.moving()) >= 2


def test_a_moving_disc_cannot_be_flicked_again():
    """Otherwise you would be steering one in flight, which is a different game
    and a worse one."""
    board = make_board(discs=3)
    board.set_input(1, {"flick": {"disc": 0, "angle": -1.5, "power": 0.9}})
    board.step(1 / 40)
    assert board.discs[0].moving()

    board.cooldown[1] = 0.0
    board.set_input(1, {"flick": {"disc": 0, "angle": 1.5, "power": 0.9}})
    board.step(1 / 40)
    assert board.shots[1] == 1, "a disc already rolling took a second flick"


def test_the_cooldown_gives_the_table_a_rhythm():
    """Without it one player empties their whole half in a fifth of a second
    while the other is still lining one up — which is not a faster game."""
    board = make_board(discs=4)
    for disc_id in (0, 1, 2, 3):
        board.set_input(1, {"flick": {"disc": disc_id, "angle": -1.5, "power": 0.7}})
        board.step(1 / 40)
    assert board.shots[1] == 1
    assert physics.FLICK_COOLDOWN > 4 / 40


def test_you_cannot_reach_over_the_wall():
    board = make_board(discs=3)
    theirs = next(d for d in board.discs if d.owner == physics.TOP)
    board.set_input(1, {"flick": {"disc": theirs.id, "angle": 1.5, "power": 0.6}})
    board.step(1 / 40)
    assert board.shots[1] == 0
    assert not theirs.moving()


def test_a_disc_of_theirs_in_your_half_is_yours_to_flick():
    """The defence the game is built on: a disc of theirs in your camp has
    scored, and sending it back over the wall un-scores it."""
    board = make_board(discs=3)
    intruder = next(d for d in board.discs if d.owner == physics.TOP)
    intruder.x, intruder.y = physics.W * 0.5, physics.H * 0.9
    assert board.snapshot()["scored"]["2"] == 1

    board.set_input(1, {"flick": {"disc": intruder.id, "angle": -1.57, "power": 0.9}})
    board.step(1 / 40)
    assert board.shots[1] == 1
    assert intruder.moving()


def test_a_nonsense_flick_is_ignored_rather_than_simulated():
    board = make_board(discs=3)
    for payload in (
        {"flick": {"disc": 999, "angle": 0, "power": 0.5}},
        {"flick": {"disc": 0, "angle": float("nan"), "power": 0.5}},
        {"flick": {"disc": 0, "angle": 0.0, "power": 0.0}},
        {"flick": {"disc": 0, "angle": 0.0}},
        {"flick": "gauche"},
        {},
    ):
        board.set_input(1, payload)
        board.step(1 / 40)
    assert board.shots[1] == 0
    assert all(math.isfinite(v) for d in board.discs for v in (d.x, d.y))


def test_a_stranger_cannot_flick_anything():
    board = make_board(discs=3)
    board.set_input(999, {"flick": {"disc": 0, "angle": -1.5, "power": 0.8}})
    board.step(1 / 40)
    assert board.shots == {1: 0, 2: 0}


def test_getting_every_disc_across_wins():
    """On the bare table, deliberately. The rule under test is "all of them
    across ends the game" — on a furnished board this would be a test of one
    particular rebound instead, and it would break every time a peg moved."""
    board = make_board(discs=2, layout="nu")
    for disc in board.discs:
        if disc.owner == physics.BOTTOM:
            disc.y = 120.0                # already deep in the top camp
    mine = next(d for d in board.discs if d.owner == physics.BOTTOM)
    mine.x, mine.y = physics.W / 2, physics.WALL_Y + 60

    board.set_input(1, {"flick": {"disc": mine.id, "angle": -math.pi / 2, "power": 0.4}})
    rest(board)
    assert physics.camp_of(mine) == physics.TOP
    assert board.finished is True
    assert board.winner == 1


def test_a_disc_merely_passing_through_does_not_win_it():
    """Winning needs your discs *stopped* across. Without that the game ends
    mid-flight on a disc that is on its way to a cushion and straight back."""
    board = make_board(discs=1, layout="nu")
    mine = next(d for d in board.discs if d.owner == physics.BOTTOM)
    mine.x, mine.y = physics.W / 2, physics.WALL_Y + 40
    physics.launch(mine, -math.pi / 2, 1.0)          # flat out at the far wall

    crossed_while_moving = False
    for _ in range(240):
        board.step(1 / 120)
        if physics.camp_of(mine) == physics.TOP and mine.moving():
            crossed_while_moving = True
            assert not board.finished, "called it while the disc was still flying"
    assert crossed_while_moving, "the disc never actually crossed — bad setup"


def test_both_sets_home_on_the_same_tick_is_a_draw():
    """Set up at the state rather than shot into it: arranging two live sets to
    come to rest on the same tick is a test of my aim, not of the rule."""
    board = make_board(discs=1, layout="nu")
    for disc in board.discs:
        disc.y = 120.0 if disc.owner == physics.BOTTOM else physics.H - 120.0
    board.step(1 / 40)
    assert board.finished is True
    assert board.winner is None


def test_the_last_disc_arriving_ends_it_there_and_then():
    """No round to finish, no turn to hand back. The table is live, so the game
    is over the moment the condition is true — including while your duo still has
    a disc rolling."""
    board = make_board(discs=1, layout="nu")
    theirs = next(d for d in board.discs if d.owner == physics.TOP)
    theirs.y = physics.H * 0.9                        # their last disc, home
    mine = next(d for d in board.discs if d.owner == physics.BOTTOM)
    physics.launch(mine, -math.pi / 2, 0.9)           # yours still in flight

    board.step(1 / 40)
    assert board.finished is True
    assert board.winner == 2


def test_the_clock_decides_a_game_nobody_finished():
    board = make_board(discs=3, seconds=45)
    board.time = 44.9
    board.step(0.2)
    assert board.finished is True
    assert any(e.get("timeout") for e in board.events)


def test_an_even_clock_finish_is_a_draw():
    board = make_board(discs=3, seconds=45)
    board.time = 45.0
    board.step(0.05)
    assert board.winner is None, "neither of you got anything across"


def test_the_creator_keeps_the_bottom_whatever_order_the_couple_lists():
    assert Board([7, 3], bottom=3).camps == {7: physics.TOP, 3: physics.BOTTOM}
    assert Board([3, 7], bottom=3).camps == {3: physics.BOTTOM, 7: physics.TOP}


def test_the_snapshot_carries_everything_the_client_draws():
    board = make_board(discs=3, layout="atelier")
    board.step(1 / 40)
    snap = board.snapshot()
    assert {"t", "left", "discs", "table", "board", "camps", "scored",
            "shots", "cool", "per_player", "over", "winner"} <= set(snap)
    assert snap["table"]["sand"], "the atelier has sand and the client draws it"


def test_events_are_drained_so_they_are_never_sent_twice():
    board = make_board(discs=3)
    board.events.append({"t": "test"})
    assert board.snapshot()["events"] == [{"t": "test"}]
    assert board.snapshot()["events"] == []


def test_a_long_scramble_does_not_send_an_unbounded_pile_of_contacts():
    """Contacts are cheap to make and expensive to send. The client only draws a
    spark for each, and a snapshot carrying hundreds is a snapshot nobody reads."""
    board = make_board(discs=6, layout="atelier")
    for _ in range(20):
        board.events.append({"t": "peg", "x": 1, "y": 1})
    board.step(1 / 40)
    assert len(board.events) <= 60
