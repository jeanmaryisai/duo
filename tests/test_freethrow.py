"""Lancer franc: the physics has to be *possible*, and the same for both.

The failure mode that would ruin this game is a court where no shot can go in —
proportions that look fine but put the ring above the ball's apex. So the first
test is a brute-force sweep proving every distance is makeable, and the rest pin
the turn order and the scoring.
"""
from __future__ import annotations

import types

import pytest

from apps.games.core.engine import ActionError
from apps.games.freethrow import shot as physics
from apps.games.freethrow.engine import FreeThrowEngine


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


def make_match(shots=2, wind=0, walk_back=False):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1, pk=7,
        config={"shots": shots, "wind": wind, "walk_back": walk_back}, state={},
    )
    engine = FreeThrowEngine()
    match.state = engine.initial_state(match)
    return engine, match, a, b


def find_make(distance, wind=0.0):
    """A coarse sweep for an angle/power that scores at this distance."""
    conditions = physics.Conditions(distance=distance, wind=wind)
    for angle in range(25, 80):
        for power in range(30, 101, 2):
            result = physics.shoot(angle, power / 100, conditions)
            if result["made"]:
                return angle, power / 100
    return None


# --- physics ----------------------------------------------------------------
@pytest.mark.parametrize("distance", physics.DISTANCES)
def test_every_distance_can_actually_be_scored(distance):
    """A court where the ball cannot reach the ring while descending is not a
    hard game, it is a broken one."""
    assert find_make(distance) is not None, f"no shot scores from {distance}"


def _x_at_rim(result):
    """Where the ball is when it comes back *down* to ring height — the moment
    that decides a shot. Measuring on the way up would be measuring before the
    wind has had any time to act."""
    frames = result["frames"]
    for (_, y0), (x1, y1) in zip(frames, frames[1:]):
        if y0 <= physics.RIM_Y < y1:
            return x1
    return None


def test_wind_pushes_the_ball_off_line():
    """Wind has to matter, or announcing it before the shot is theatre.

    Measured as displacement rather than as "this shot now misses": a rim can
    still bank a badly blown ball in, and that is the physics working, not a
    reason to fail.
    """
    calm = physics.shoot(52, 0.8, physics.Conditions())
    with_wind = physics.shoot(52, 0.8, physics.Conditions(wind=140))
    against = physics.shoot(52, 0.8, physics.Conditions(wind=-140))

    assert _x_at_rim(with_wind) > _x_at_rim(calm) > _x_at_rim(against)
    # And the shove is big enough to matter next to a ring you must hit within.
    assert _x_at_rim(with_wind) - _x_at_rim(against) > physics.RIM_HALF


def test_a_shot_always_comes_back_with_a_path_to_draw():
    result = physics.shoot(45, 0.8, physics.Conditions())
    assert len(result["frames"]) > 5
    assert all(len(point) == 2 for point in result["frames"])


def test_the_ball_never_ends_up_under_the_floor():
    for angle in (10, 45, 88):
        for power in (0.0, 0.5, 1.0):
            result = physics.shoot(angle, power, physics.Conditions())
            lowest = max(point[1] for point in result["frames"])
            assert lowest <= physics.FLOOR_Y + 1


def test_nonsense_aim_is_clamped_rather_than_crashing():
    assert physics.shoot(-999, 40, physics.Conditions())["frames"]
    assert physics.shoot(1e9, -3, physics.Conditions())["frames"]


def test_a_swish_needs_clean_net():
    """`swish` must imply `made`, never the other way round."""
    for angle in range(20, 80, 3):
        for power in range(30, 101, 5):
            result = physics.shoot(angle, power / 100, physics.Conditions())
            if result["swish"]:
                assert result["made"] and not result["rim"] and not result["board"]


def test_conditions_are_reproducible_and_shared():
    """Both browsers and any replay must agree on what the wind was."""
    a = physics.conditions_for(seed=42, index=3, wind_max=100)
    b = physics.conditions_for(seed=42, index=3, wind_max=100)
    assert (a.distance, a.wind) == (b.distance, b.wind)
    assert physics.conditions_for(seed=42, index=4, wind_max=100).wind != a.wind


def test_the_hoop_walks_back_in_pairs_so_both_shoot_the_same_distance():
    distances = [
        physics.conditions_for(seed=1, index=i, distances=physics.DISTANCES).distance
        for i in range(8)
    ]
    assert distances[0] == distances[1]
    assert distances[2] == distances[3] > distances[0]


# --- the engine -------------------------------------------------------------
def test_you_cannot_shoot_out_of_turn():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, b, "shoot", {"angle": 45, "power": 0.8})


def test_turns_alternate():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "shoot", {"angle": 45, "power": 0.8})
    assert match.state["turn"] == b.pk
    engine.dispatch(match, b, "shoot", {"angle": 45, "power": 0.8})
    assert match.state["turn"] == a.pk


def test_the_match_ends_when_both_have_used_every_ball():
    engine, match, a, b = make_match(shots=2)
    outcomes = []
    for _ in range(2):
        outcomes.append(engine.dispatch(match, a, "shoot", {"angle": 45, "power": 0.8}))
        outcomes.append(engine.dispatch(match, b, "shoot", {"angle": 45, "power": 0.8}))
    assert [o.finished for o in outcomes] == [False, False, False, True]


def test_a_missing_aim_is_refused():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "shoot", {"power": 0.8})


def test_the_trajectory_stays_out_of_the_permanent_ledger():
    """`frames` is a hundred coordinate pairs; the event log is append-only."""
    engine, match, a, b = make_match()
    outcome = engine.dispatch(match, a, "shoot", {"angle": 45, "power": 0.8})
    assert "frames" not in outcome.events[0].payload
    assert "frames" in match.state["last"], "but the current shot is still replayable"


def test_both_partners_see_the_same_upcoming_conditions():
    engine, match, a, b = make_match(wind=100)
    assert engine.public_state(match, a)["next"] == engine.public_state(match, b)["next"]


def test_the_better_shooter_wins():
    engine, match, a, b = make_match(shots=1)
    angle, power = find_make(physics.DISTANCES[0])
    engine.dispatch(match, a, "shoot", {"angle": angle, "power": power})
    engine.dispatch(match, b, "shoot", {"angle": 80, "power": 0.05})   # an air ball

    rows = {row["user_id"]: row for row in engine.results(match)}
    assert rows[1]["outcome"] == "win"
    assert rows[2]["outcome"] == "loss"


def test_two_equally_bad_shooters_draw():
    engine, match, a, b = make_match(shots=1)
    engine.dispatch(match, a, "shoot", {"angle": 80, "power": 0.02})
    engine.dispatch(match, b, "shoot", {"angle": 80, "power": 0.02})
    assert {row["outcome"] for row in engine.results(match)} == {"draw"}
