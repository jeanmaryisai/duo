"""Disques: the board must be closed, the gap must be passable, and a disc
sitting half in the wall must not count as having crossed.

The physics is the risk here — a leak in the cushions or a disc that tunnels
through the middle wall would only show up mid-game — so most of this is about
containment and about what "in the other camp" means.
"""
from __future__ import annotations

import math
import types

import pytest

from apps.games.core.engine import ActionError
from apps.games.discs import board as physics
from apps.games.discs.engine import DiscsEngine


class FakeUser:
    def __init__(self, pk):
        self.pk = pk


class FakeCouple:
    def __init__(self, users):
        self._users = users

    def members(self):
        return self._users

    def partner_of(self, user):
        return next(u for u in self._users if u.pk != user.pk)


def make_match(discs=3, layout="classique"):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1, pk=5,
        config={"discs": discs, "layout": layout}, state={},
    )
    engine = DiscsEngine()
    match.state = engine.initial_state(match)
    return engine, match, a, b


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
        physics.simulate([disc], physics.Table(sand=sand))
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
    physics.simulate(discs, physics.layout(name))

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
    physics.simulate(discs, table)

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
    physics.simulate([disc], physics.Table())
    assert physics.camp_of(disc) != physics.TOP


def test_everything_comes_to_rest():
    discs = physics.starting_discs(4)
    for disc in discs:
        physics.launch(disc, 0.7, 1.0)
    played = physics.simulate(discs, physics.layout())
    assert played["seconds"] < physics.MAX_TIME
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
                physics.simulate(trial, table)
                if physics.camp_of(trial[disc_id]) == physics.TOP:
                    routes += 1
        assert routes, f"disc {disc_id} has no way across on {name!r}"


def test_frames_carry_every_disc_in_a_stable_order():
    discs = physics.starting_discs(3)
    physics.launch(discs[0], -1.2, 0.9)
    played = physics.simulate(discs, physics.layout())
    assert all(len(row) == len(discs) * 2 for row in played["frames"])
    assert len(played["frames"]) > 3


# --- the engine -------------------------------------------------------------
def test_you_cannot_flick_out_of_turn():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, b, "flick", {"disc": 0, "angle": -1.5, "power": 0.8})


def test_you_may_flick_one_of_your_partners_discs():
    """The defining rule of this game: their discs are fair game too."""
    engine, match, a, b = make_match(discs=3)
    theirs = next(d for d in match.state["discs"] if d["owner"] == physics.TOP)
    outcome = engine.dispatch(match, a, "flick",
                              {"disc": theirs["id"], "angle": 1.5, "power": 0.6})
    assert outcome.events[0].payload["borrowed"] is True
    assert match.state["turn"] == b.pk


def test_a_disc_that_does_not_exist_is_refused():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "flick", {"disc": 999, "angle": 0, "power": 0.5})


def test_a_nonsense_shot_is_refused_rather_than_simulated():
    engine, match, a, b = make_match()
    for payload in (
        {"disc": 0, "angle": float("nan"), "power": 0.5},
        {"disc": 0, "angle": 0.0, "power": 0.0},
        {"disc": 0, "angle": 0.0},
    ):
        with pytest.raises(ActionError):
            engine.dispatch(match, a, "flick", payload)


def test_getting_every_disc_across_wins_the_match():
    """On the bare table, deliberately. The rule under test is "all of them
    across ends the game" — running it on a furnished board would make it a test
    of one particular rebound instead, and it would break every time a peg
    moved."""
    engine, match, a, b = make_match(discs=2, layout="nu")
    discs = physics.load(match.state["discs"])
    for disc in discs:
        if disc.owner == physics.BOTTOM:
            disc.y = 120.0            # already deep in the top camp
    # …except one, which we now nudge across: sitting in the mouth of the gap,
    # lined up with it, with just enough power to clear the wall.
    discs[0].x = physics.W / 2
    discs[0].y = physics.WALL_Y + 60
    match.state["discs"] = physics.dump(discs)

    outcome = engine.dispatch(match, a, "flick",
                              {"disc": discs[0].id, "angle": -math.pi / 2, "power": 0.4})
    assert physics.camp_of(physics.load(match.state["discs"])[0]) == physics.TOP
    assert match.state["winner"] == a.pk
    assert outcome.finished is True


def test_the_projection_tells_each_player_which_end_is_theirs():
    engine, match, a, b = make_match()
    assert engine.public_state(match, a)["you_are"] == physics.BOTTOM
    assert engine.public_state(match, b)["you_are"] == physics.TOP


def test_results_reward_the_winner_and_count_the_progress():
    engine, match, a, b = make_match(discs=2)
    discs = physics.load(match.state["discs"])
    for disc in discs:
        if disc.owner == physics.BOTTOM:
            disc.y = 120.0
    match.state["discs"] = physics.dump(discs)
    match.state["winner"] = a.pk

    rows = {row["user_id"]: row for row in engine.results(match)}
    assert rows[1]["outcome"] == "win"
    assert rows[1]["detail"]["across"] == 2
    assert rows[1]["score"] > rows[2]["score"]
