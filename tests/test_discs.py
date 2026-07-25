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


# --- containment ------------------------------------------------------------
@pytest.mark.parametrize("angle", [a * math.pi / 6 for a in range(12)])
def test_nothing_ever_leaves_the_table(angle):
    discs = physics.starting_discs(4)
    physics.launch(discs[0], angle, 1.0)
    physics.launch(discs[1], angle + 1.0, 1.0)
    physics.simulate(discs, physics.pegs())

    for disc in discs:
        assert physics.EDGE - 1 <= disc.x <= physics.W - physics.EDGE + 1
        assert physics.EDGE - 1 <= disc.y <= physics.H - physics.EDGE + 1


def test_a_disc_fired_at_the_wall_does_not_tunnel_through_it():
    """Straight at a slab, at full power: it must come back, not appear on the
    other side."""
    disc = physics.Disc(id=0, owner=physics.BOTTOM, x=80, y=physics.WALL_Y + 200)
    physics.launch(disc, -math.pi / 2, 1.0)          # straight up
    physics.simulate([disc], [])
    assert physics.camp_of(disc) != physics.TOP


def test_everything_comes_to_rest():
    discs = physics.starting_discs(4)
    for disc in discs:
        physics.launch(disc, 0.7, 1.0)
    played = physics.simulate(discs, physics.pegs())
    assert played["seconds"] < physics.MAX_TIME
    assert all(not d.moving() for d in discs)


def test_a_shot_can_be_aimed_through_the_gap():
    """The whole game depends on this being possible from a normal position."""
    discs = physics.starting_discs(4)
    source = discs[0]
    made = False
    base = math.atan2(physics.WALL_Y - 40 - source.y, physics.W / 2 - source.x)
    for delta in (-0.06, -0.03, 0.0, 0.03, 0.06):
        for power in (0.7, 0.85, 1.0):
            trial = physics.starting_discs(4)
            physics.launch(trial[0], base + delta, power)
            physics.simulate(trial, physics.pegs())
            if physics.camp_of(trial[0]) == physics.TOP:
                made = True
    assert made, "no aim at the gap ever gets a disc across"


def test_frames_carry_every_disc_in_a_stable_order():
    discs = physics.starting_discs(3)
    physics.launch(discs[0], -1.2, 0.9)
    played = physics.simulate(discs, physics.pegs())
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
    engine, match, a, b = make_match(discs=2)
    # Place a's discs one flick away from being fully across.
    discs = physics.load(match.state["discs"])
    for disc in discs:
        if disc.owner == physics.BOTTOM:
            disc.y = 120.0            # already deep in the top camp
    # …except one, which we now shoot across. Placed just above the centre peg
    # and lined up with the opening, so this is a clean run at the gap.
    discs[0].x = physics.W / 2
    discs[0].y = physics.WALL_Y + 90
    match.state["discs"] = physics.dump(discs)

    outcome = engine.dispatch(match, a, "flick",
                              {"disc": discs[0].id, "angle": -math.pi / 2, "power": 0.75})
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
