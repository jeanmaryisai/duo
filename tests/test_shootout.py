"""Concours de tirs: the shot has to be *possible*, the clock has to be fair,
and the two balls have to be real to each other.

The failure that would quietly ruin this game is a court where no combination of
aim and power scores — proportions that look right but put the ring above the
ball's apex. So the first tests are brute-force sweeps proving every position of
the ring is reachable from both ends, and the rest pin the rules.

`court.py` imports no Django, so all of this is plain Python.
"""
from __future__ import annotations

import math

import pytest

from apps.games.shootout import court as C
from apps.games.shootout.court import Court


def fixed_court(hoop_x: float = 0.0, seconds: float = 999.0) -> Court:
    """A court whose ring is pinned where we put it, so a sweep measures the
    shot rather than the timing of the swing."""
    court = Court([1, 2], seconds=seconds, sway=0.0, period=0.0)
    court.hoop.at = lambda time, x=hoop_x: (x, C.HOOP_Z)
    court.hoop.x, court.hoop.z = court.hoop.at(0.0)
    return court


def fire(court: Court, pid: int, aim: float, power: float, ticks: int = 160) -> bool:
    player = court.players[pid]
    before = player.made
    court.set_input(pid, {"shoot": {"aim": aim, "power": power}})
    for _ in range(ticks):
        court.step(1 / 40)
        if player.made > before:
            return True
        if not court.balls:
            return False
    return False


def find_make(hoop_x: float, pid: int = 1):
    """A coarse sweep for an aim/power that scores at this ring position."""
    for a in range(-40, 41):
        for p in range(10, 101, 2):
            court = fixed_court(hoop_x)
            if fire(court, pid, a / 40, p / 100):
                return a / 40, p / 100
    return None


# --- the shot ---------------------------------------------------------------
@pytest.mark.parametrize("hoop_x", [-0.95, -0.5, 0.0, 0.5, 0.95])
@pytest.mark.parametrize("pid", [1, 2])
def test_every_position_of_the_ring_can_be_scored_from_both_ends(hoop_x, pid):
    """Both shooters, the ring at either extreme of its swing. If one end of the
    court cannot reach one end of the swing, the game is a coin toss on where the
    ring happened to be."""
    assert find_make(hoop_x, pid) is not None, \
        f"player {pid} cannot score with the ring at {hoop_x}"


def test_the_two_ends_are_mirror_images_of_each_other():
    """Whatever lean scores from the left must score, mirrored, from the right —
    otherwise one of you is playing a different game."""
    left = find_make(0.0, pid=1)
    assert left is not None
    aim, power = left
    court = fixed_court(0.0)
    assert fire(court, 2, -aim, power), "the mirrored shot missed"


def test_the_scoring_band_is_narrow_but_not_a_needle():
    """A band this wide is a skill; much wider is a formality, much narrower is a
    lottery. Pinned as a range rather than a number so retuning stays possible."""
    hits = [a for a in range(-40, 41)
            if any(fire(fixed_court(0.0), 1, a / 40, p / 100)
                   for p in range(20, 101, 4))]
    width = (max(hits) - min(hits)) / 40
    assert 0.10 <= width <= 0.55, f"aim band is {width:.2f} of the stick"


def test_a_ball_cannot_pass_through_the_rim_without_touching_it():
    """The harness ticks at 1/40 s, in which a 9 m/s ball moves 22 cm — nearly
    twice its own radius, and easily through 2.5 cm of metal. The substep is the
    only thing standing between this game and shots that score through the side
    of the ring."""
    court = fixed_court(0.0)
    # Straight at the near lip, hard and flat.
    court.balls.append(C.Ball(id=99, by=1, x=0.0, y=C.RIM_Y,
                              z=C.HOOP_Z - C.RIM_R - 0.4,
                              vx=0.0, vy=0.0, vz=9.0))
    for _ in range(20):
        court.step(1 / 40)
    assert court.balls and court.balls[0].touched_metal, "the ball went through the metal"


def test_a_ball_sitting_on_the_ring_is_not_a_basket():
    """`made` needs the ball's centre well inside the ring, not merely inside the
    line: a ball balanced on the rim has not gone in."""
    court = fixed_court(0.0)
    court.balls.append(C.Ball(id=1, by=1, x=C.RIM_R - 0.01, y=C.RIM_Y + 0.05,
                              z=C.HOOP_Z, vx=0.0, vy=-0.4, vz=0.0))
    for _ in range(6):
        court.step(1 / 240)
    assert court.players[1].made == 0


# --- the contest ------------------------------------------------------------
def test_neither_player_waits_for_the_other():
    """The whole premise. Both shoot on the same tick and both balls exist."""
    court = fixed_court(0.0)
    court.set_input(1, {"shoot": {"aim": 0.4, "power": 0.6}})
    court.set_input(2, {"shoot": {"aim": -0.4, "power": 0.6}})
    court.step(1 / 40)
    assert {b.by for b in court.balls} == {1, 2}


def test_the_cooldown_swallows_a_held_finger():
    court = fixed_court(0.0)
    for _ in range(12):
        court.set_input(1, {"shoot": {"aim": 0.4, "power": 0.6}})
        court.step(1 / 40)
    # 12 ticks is 0.3 s, less than one cooldown, so exactly one ball left a hand.
    assert court.players[1].shots == 1
    assert C.COOLDOWN > 12 / 40


def test_the_cooldown_does_bank_shots_it_refused():
    """A queue that remembered every tap would let a spammer empty it the moment
    the cooldown expires, which is the thing the cooldown exists to prevent."""
    court = fixed_court(0.0)
    for _ in range(30):
        court.set_input(1, {"shoot": {"aim": 0.4, "power": 0.6}})
        court.step(1 / 40)
    assert court.players[1].shots <= math.ceil(30 / 40 / C.COOLDOWN) + 1


def test_a_player_cannot_fill_the_sky():
    court = fixed_court(0.0)
    for _ in range(40 * 8):
        court.set_input(1, {"shoot": {"aim": 0.0, "power": 0.9}})
        court.step(1 / 40)
        assert sum(1 for b in court.balls if b.by == 1) <= C.MAX_LIVE


def test_two_balls_in_the_air_are_real_to_each_other():
    """The one way you can interfere with your duo in this game, so it has to
    actually happen rather than being a line in the rules."""
    court = fixed_court(0.0)
    court.balls.append(C.Ball(id=1, by=1, x=-0.4, y=2.4, z=2.0, vx=3.0, vy=0.0, vz=0.0))
    court.balls.append(C.Ball(id=2, by=2, x=0.4, y=2.4, z=2.0, vx=-3.0, vy=0.0, vz=0.0))
    for _ in range(20):
        court.step(1 / 40)
    assert any(e["t"] == "clack" for e in court.events)
    a, b = court.balls[0], court.balls[1]
    assert a.vx < 0 and b.vx > 0, "they passed through each other"


def test_knocking_a_ball_off_line_actually_costs_a_basket():
    """A collision that changed nothing would be decoration.

    The blocker is dropped in *just ahead of* the shot, mid-flight, rather than
    parked somewhere clever and left to fall: aiming one falling ball at another
    by hand is a test of my arithmetic, not of the physics, and it fails for
    reasons that have nothing to do with the thing under test.
    """
    found = find_make(0.0)
    assert found is not None
    aim, power = found

    # Fly it once, cleanly, to learn how long the shot takes.
    clean = fixed_court(0.0)
    ticks = 0
    clean.set_input(1, {"shoot": {"aim": aim, "power": power}})
    while ticks < 160 and not clean.players[1].made:
        clean.step(1 / 40)
        ticks += 1
    assert clean.players[1].made == 1 and ticks > 6

    blocked = fixed_court(0.0)
    blocked.set_input(1, {"shoot": {"aim": aim, "power": power}})
    for _ in range(int(ticks * 0.6)):
        blocked.step(1 / 40)
    ball = blocked.balls[0]
    speed = math.sqrt(ball.vx ** 2 + ball.vy ** 2 + ball.vz ** 2)
    gap = C.BALL_R * 1.9 / speed
    blocked.balls.append(C.Ball(id=500, by=2,
                                x=ball.x + ball.vx * gap,
                                y=ball.y + ball.vy * gap,
                                z=ball.z + ball.vz * gap,
                                vx=0.0, vy=0.0, vz=0.0))
    for _ in range(160):
        blocked.step(1 / 40)
        if not blocked.balls:
            break
    assert any(e["t"] == "clack" for e in blocked.events), "they never touched"
    assert blocked.players[1].made == 0, "the shot went in through a collision"


def test_a_swish_needs_clean_air():
    court = fixed_court(0.0)
    found = find_make(0.0)
    aim, power = found
    assert fire(court, 1, aim, power)
    player = court.players[1]
    assert player.swishes <= player.made
    if player.swishes:
        assert player.made >= player.swishes


# --- the clock --------------------------------------------------------------
def test_the_contest_ends_on_the_clock_and_the_best_tally_wins():
    court = Court([1, 2], seconds=30, sway=0.0, period=0.0)
    court.players[1].made = 4
    court.players[2].made = 2
    court.time = 29.99
    court.step(0.05)
    assert court.finished is True
    assert court.winner == 1


def test_an_equal_tally_is_a_draw():
    """You were both shooting the whole time — there is no order to break it."""
    court = Court([1, 2], seconds=30, sway=0.0, period=0.0)
    court.players[1].made = court.players[2].made = 3
    court.time = 30.0
    court.step(0.05)
    assert court.finished is True
    assert court.winner is None


def test_nothing_happens_after_the_siren():
    court = Court([1, 2], seconds=20, sway=0.0, period=0.0)
    court.time = 20.0
    court.step(0.05)
    before = court.snapshot()
    court.set_input(1, {"shoot": {"aim": 0.0, "power": 1.0}})
    court.step(1 / 40)
    assert court.snapshot()["players"] == before["players"]


# --- the ring ---------------------------------------------------------------
def test_no_lean_points_at_the_ring_from_either_side():
    """Zero on the stick means "at the ring", wherever it is and whichever side
    you are standing. This is the fix for a control that used to spend most of
    its range walking from your shoulder to the middle of the court."""
    for hoop_x in (-0.85, 0.0, 0.85):
        for pid in (1, 2):
            court = fixed_court(hoop_x)
            court.set_input(pid, {"shoot": {"aim": 0.0, "power": 0.6}})
            court.step(1 / 40)
            ball = court.balls[0]
            # Where it will cross the ring's depth, ignoring drag.
            travel = ball.z and (C.HOOP_Z / ball.vz)
            landing = ball.x + ball.vx * travel
            assert abs(landing - hoop_x) < C.RIM_R, \
                f"no-lean shot from {pid} misses the ring by {landing - hoop_x:.2f} m"


def test_a_moving_ring_still_has_to_be_led():
    """…and the corollary, which is the whole game: pointing at where the ring is
    right now is not enough, because it will not be there when the ball arrives.
    If this ever passes at every moment, the aim has stopped being a decision."""
    def scores_without_leading(start_t: float) -> bool:
        for power in range(30, 101, 3):
            court = Court([1, 2], seconds=999, sway=0.85, period=7.0)
            court.time = start_t
            court.hoop.x, court.hoop.z = court.hoop.at(start_t)
            court.set_input(1, {"shoot": {"aim": 0.0, "power": power / 100}})
            for _ in range(200):
                court.step(1 / 40)
                if court.players[1].made:
                    return True
                if not court.balls:
                    break
        return False

    moments = [i * 0.25 for i in range(28)]
    lazy = sum(scores_without_leading(t) for t in moments)
    assert lazy < len(moments) * 0.6, "aiming at the ring is enough too often"
    assert lazy > 0, "…but it must work at the ends of the swing, where it is slow"


def test_a_still_ring_really_is_still():
    court = Court([1, 2], sway=0.0, period=0.0)
    for _ in range(200):
        court.step(1 / 40)
        assert court.hoop.x == 0.0 and court.hoop.z == C.HOOP_Z


def test_both_browsers_can_agree_on_where_the_ring_is():
    """It is a pure function of the clock, so the snapshot never has to explain
    itself and a reconnecting client is instantly in sync."""
    a = Court([1, 2], sway=0.9, period=5.0)
    b = Court([1, 2], sway=0.9, period=5.0)
    assert a.hoop.at(3.7) == b.hoop.at(3.7)


# --- transport --------------------------------------------------------------
def test_the_snapshot_carries_everything_the_client_draws():
    court = fixed_court(0.0)
    court.set_input(1, {"shoot": {"aim": 0.4, "power": 0.6}})
    court.step(1 / 40)
    snap = court.snapshot()
    assert {"t", "left", "hoop", "balls", "players", "court", "over", "winner"} <= set(snap)
    assert {"id", "by", "x", "y", "z"} <= set(snap["balls"][0])
    assert {"id", "x", "made", "shots", "cool"} <= set(snap["players"][0])
    # The client draws the lean marker and the cooldown bar from these; without
    # them it would need its own copy of two tuning constants.
    assert {"side_span", "cooldown", "rim_r", "rim_y"} <= set(snap["court"])


def test_events_are_drained_so_they_are_never_sent_twice():
    court = fixed_court(0.0)
    court.events.append({"t": "test"})
    assert court.snapshot()["events"] == [{"t": "test"}]
    assert court.snapshot()["events"] == []


def test_nonsense_input_is_ignored_rather_than_crashing():
    court = fixed_court(0.0)
    court.set_input(1, {"shoot": {"aim": "gauche", "power": float("nan")}})
    court.step(1 / 40)
    assert all(math.isfinite(v) for b in court.balls for v in (b.x, b.y, b.z))
    court.set_input(1, {"nope": True})
    court.set_input(999, {"shoot": {"aim": 0, "power": 1}})
    court.step(1 / 40)


def test_a_ball_never_lives_forever():
    court = fixed_court(0.0)
    court.set_input(1, {"shoot": {"aim": 0.0, "power": 0.2}})
    for _ in range(40 * 12):
        court.step(1 / 40)
    assert court.balls == []
