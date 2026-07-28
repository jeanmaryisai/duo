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


def make_match(shots=2, tunnels=0, walk_back=False):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1, pk=7,
        config={"shots": shots, "tunnels": tunnels, "walk_back": walk_back}, state={},
    )
    engine = FreeThrowEngine()
    match.state = engine.initial_state(match)
    return engine, match, a, b


def find_make(distance, conditions=None):
    """A coarse sweep for an angle/power that scores at this distance."""
    conditions = conditions or physics.Conditions(distance=distance)
    for angle in range(25, 80):
        for power in range(20, 101, 2):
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
    that decides a shot."""
    frames = result["frames"]
    for (_, y0), (x1, y1) in zip(frames, frames[1:], strict=False):
        if y0 <= physics.RIM_Y < y1:
            return x1
    return None


def _band(dx, power=1.0, y=None, h=120.0):
    return physics.Conditions(tunnels=(
        physics.Tunnel(y=y if y is not None else physics.RIM_Y, h=h, dx=dx, dy=0.0, power=power),
    ))


def test_a_tunnel_pushes_the_ball_the_way_its_arrows_point():
    """The air has to matter, or drawing it is theatre.

    Measured as displacement rather than as "this shot now misses": a rim can
    still bank a badly blown ball in, and that is the physics working, not a
    reason to fail.
    """
    # A shot that actually comes back down to ring height inside the court, in
    # air gentle enough not to blow it clean off the far edge.
    calm = physics.shoot(60, 0.5, physics.Conditions())
    downwind = physics.shoot(60, 0.5, _band(1.0, power=0.6))
    upwind = physics.shoot(60, 0.5, _band(-1.0, power=0.6))

    assert _x_at_rim(downwind) > _x_at_rim(calm) > _x_at_rim(upwind)
    # And the shove is big enough to matter next to a ring you must hit within.
    assert _x_at_rim(downwind) - _x_at_rim(upwind) > physics.RIM_HALF


def test_air_only_pushes_inside_its_own_band():
    """The whole point of a tunnel over a global wind: fly around it and it does
    nothing at all. That locality is the entire design — a band you can dodge is
    a band worth drawing."""
    calm = physics.shoot(60, 0.5, physics.Conditions())
    # Placed just above the top of this shot's arc, so the ball never enters it.
    apex = min(point[1] for point in calm["frames"])
    missed = physics.shoot(60, 0.5, _band(1.0, y=apex - 80, h=40.0))

    assert missed["frames"] == calm["frames"]
    assert missed["blown"] is False
    assert calm["blown"] is False


def test_a_shot_reports_whether_the_air_touched_it():
    blown = physics.shoot(60, 0.5, _band(1.0))
    assert blown["blown"] is True


def test_a_shot_carries_the_tunnels_it_was_taken_in():
    """The replay is drawn from this, so it has to describe its own weather."""
    result = physics.shoot(60, 0.5, _band(-1.0, power=0.6))
    assert result["tunnels"] == [{"y": physics.RIM_Y, "h": 120.0, "dx": -1.0, "dy": 0.0, "power": 0.6}]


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
    """Both browsers and any replay must agree on where the air was."""
    a = physics.conditions_for(seed=42, round_index=3, tunnels=2)
    b = physics.conditions_for(seed=42, round_index=3, tunnels=2)
    assert a.distance == b.distance
    assert [t.as_dict() for t in a.tunnels] == [t.as_dict() for t in b.tunnels]

    other = physics.conditions_for(seed=42, round_index=4, tunnels=2)
    assert [t.as_dict() for t in other.tunnels] != [t.as_dict() for t in a.tunnels]


def test_the_number_of_tunnels_is_the_number_asked_for():
    for count in (0, 1, 2, 3):
        assert len(physics.conditions_for(seed=3, round_index=0, tunnels=count).tunnels) == count


def test_tunnels_sit_in_the_air_not_on_the_floor():
    """A band across the floor would be scenery: the ball is already down."""
    for index in range(30):
        for tunnel in physics.conditions_for(seed=9, round_index=index, tunnels=3).tunnels:
            assert tunnel.y + tunnel.h / 2 < physics.FLOOR_Y
            assert tunnel.y - tunnel.h / 2 > 0


def test_a_court_with_air_is_still_scorable():
    """Two tunnels must make a shot harder, never impossible."""
    for index in range(6):
        conditions = physics.conditions_for(seed=5, round_index=index, tunnels=2,
                                            distances=physics.DISTANCES)
        assert find_make(conditions.distance, conditions) is not None, \
            f"shot {index} cannot be scored at all"


def test_the_hoop_walks_back_one_step_a_round_then_stops():
    """One step per round, and it never walks off the end of the list.

    That both partners get the same distance is no longer this function's job to
    remember — it takes a round, so it cannot tell them apart. The engine test
    `test_the_air_holds_still_until_both_have_shot` is what guards the pairing.
    """
    distances = [
        physics.conditions_for(seed=1, round_index=i, distances=physics.DISTANCES).distance
        for i in range(8)
    ]
    assert distances[:4] == list(physics.DISTANCES)
    assert distances[4:] == [physics.DISTANCES[-1]] * 4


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
    engine, match, a, b = make_match(tunnels=2)
    assert engine.public_state(match, a)["next"] == engine.public_state(match, b)["next"]


def test_the_air_holds_still_until_both_have_shot():
    """The second shooter of a round must face the *same* tunnels as the first.

    This is the whole point of seeding conditions per round: with a per-shot
    seed the two of you drew different air on the same round, so a round could
    be handed to whoever got the calmer one. `next` is what the court is drawn
    from, so comparing it is comparing what the player actually shoots into.
    """
    engine, match, a, b = make_match(shots=3, tunnels=2)

    opening = engine.public_state(match, a)["next"]
    engine.dispatch(match, a, "shoot", {"angle": 45, "power": 0.8})
    assert engine.public_state(match, b)["next"] == opening, "the air moved mid-round"

    engine.dispatch(match, b, "shoot", {"angle": 45, "power": 0.8})
    assert engine.public_state(match, a)["next"] != opening, "the air never moved at all"


def test_the_round_counter_follows_the_pair_of_shots():
    engine, match, a, b = make_match(shots=4, tunnels=1)
    seen = []
    for _ in range(4):
        for who in (a, b):
            state = engine.public_state(match, who)
            seen.append((state["round"], state["opens_round"]))
            engine.dispatch(match, who, "shoot", {"angle": 45, "power": 0.8})
    assert seen == [(1, True), (1, False), (2, True), (2, False),
                    (3, True), (3, False), (4, True), (4, False)]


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


# --- your duo puts the hoop down --------------------------------------------
def placed_match(shots=2):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1, pk=11,
        config={"shots": shots, "tunnels": 0, "walk_back": False, "placed": True},
        state={},
    )
    engine = FreeThrowEngine()
    match.state = engine.initial_state(match)
    return engine, match, a, b


def test_the_other_one_places_before_anybody_shoots():
    """The whole mode: they pick the hardest spot they think you can still make,
    and then you have to make it."""
    engine, match, a, b = placed_match()
    assert match.state["phase"] == "place"
    assert match.state["turn"] == b.pk, "the creator shoots first, so their duo places"

    with pytest.raises(ActionError):
        engine.dispatch(match, a, "shoot", {"angle": 45, "power": 0.8})

    engine.dispatch(match, b, "place", {"spot": 1.0})
    assert match.state["phase"] == "shoot"
    assert match.state["turn"] == a.pk


def test_where_they_put_it_is_where_you_shoot_from():
    engine, match, a, b = placed_match()
    engine.dispatch(match, b, "place", {"spot": 0.0})
    near = engine.public_state(match, a)["next"]["distance"]

    engine, match, a, b = placed_match()
    engine.dispatch(match, b, "place", {"spot": 1.0})
    far = engine.public_state(match, a)["next"]["distance"]

    assert near == physics.DISTANCES[0]
    assert far == physics.DISTANCES[-1] > near


def test_the_hoop_lands_where_the_finger_pointed():
    """Placing is continuous, unlike the four seeded presets. Snapping to the
    nearest of them would put the basket up to thirty units from the touch,
    which on a phone reads as the tap having missed."""
    lo, hi = physics.DISTANCES[0], physics.DISTANCES[-1]
    for spot in (0.13, 0.5, 0.77):
        engine, match, a, b = placed_match()
        engine.dispatch(match, b, "place", {"spot": spot})
        assert engine.public_state(match, a)["next"]["distance"] == \
            pytest.approx(lo + (hi - lo) * spot)


def test_every_spot_they_can_choose_can_still_be_scored():
    """They may make it hard. They may not make it impossible — a placer who can
    pick an unmakeable spot is a placer who wins by picking it every time. The
    span is continuous now, so this samples it rather than listing the presets."""
    for spot in (0.0, 0.2, 0.34, 0.5, 0.67, 0.85, 1.0):
        engine, match, a, b = placed_match()
        engine.dispatch(match, b, "place", {"spot": spot})
        conditions = engine._conditions(match, 0)
        assert find_make(conditions.distance, conditions) is not None, \
            f"nothing scores from the spot at {spot}"


def test_placing_alternates_with_shooting():
    engine, match, a, b = placed_match(shots=2)
    engine.dispatch(match, b, "place", {"spot": 0.5})
    engine.dispatch(match, a, "shoot", {"angle": 45, "power": 0.8})
    # Whoever just shot now places for their duo.
    assert match.state["phase"] == "place"
    assert match.state["turn"] == b.pk
    assert match.state["spot"] is None, "the old spot must not linger"


def test_a_nonsense_placement_is_refused():
    engine, match, a, b = placed_match()
    for payload in ({"spot": float("nan")}, {"spot": "loin"}, {}):
        with pytest.raises(ActionError):
            engine.dispatch(match, b, "place", payload)


def test_the_ordinary_modes_have_no_placing_step():
    engine, match, a, b = make_match()
    assert match.state["phase"] == "shoot"
    with pytest.raises(ActionError):
        engine.dispatch(match, b, "place", {"spot": 0.5})
