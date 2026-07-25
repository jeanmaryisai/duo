"""Désamorçage: roles, redaction, strikes and the fuse.

The interesting invariants are all about who may see and do what. Neither
partner may ever hold both halves of a module, the wire cutters have to change
hands between modules, and the deadline has to be the server's, not the
browser's.
"""
from __future__ import annotations

import types
from datetime import datetime, timedelta, timezone

import pytest

from apps.games.core.engine import ActionError
from apps.games.defuse.engine import MAX_STRIKES, DefuseEngine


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


def make_match(modules=3, seconds=240):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1, pk=99,
        config={"modules": modules, "seconds": seconds}, state={},
    )
    engine = DefuseEngine()
    match.state = engine.initial_state(match)
    return engine, match, a, b


def arm(engine, match, a, b):
    engine.dispatch(match, a, "arm", {"ready": True})
    engine.dispatch(match, b, "arm", {"ready": True})


def holder(engine, match, index=0):
    """The partner holding the bomb for `index`, and the one reading."""
    holder_id = engine._holder_id(match, index)
    users = match.couple.members()
    return (next(u for u in users if u.pk == holder_id),
            next(u for u in users if u.pk != holder_id))


def solve_current(engine, match):
    """Play the module in play correctly, whoever is holding it."""
    index = match.state["cursor"]
    module = match.state["modules"][index]
    who, _ = holder(engine, match, index)
    answer = module["answer"]
    values = answer if module["type"] == "keypad" else [answer]
    outcome = None
    for value in values:
        outcome = engine.dispatch(match, who, "input", {"value": value})
    return outcome


# --- arming -----------------------------------------------------------------
def test_the_fuse_does_not_start_until_both_are_ready():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "arm", {"ready": True})
    assert engine.public_state(match, a)["armed"] is False
    assert engine.public_state(match, a)["deadline"] is None

    engine.dispatch(match, b, "arm", {"ready": True})
    state = engine.public_state(match, a)
    assert state["armed"] is True
    assert state["deadline"] is not None


def test_nothing_can_be_touched_before_the_bomb_is_armed():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "input", {"value": 0})


def test_arming_twice_is_refused():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "arm", {"ready": True})


# --- roles ------------------------------------------------------------------
def test_the_wire_cutters_change_hands_between_modules():
    """Otherwise one of you reads a manual for the whole game."""
    engine, match, _, _ = make_match(modules=4)
    holders = [engine._holder_id(match, i) for i in range(4)]
    assert holders[0] != holders[1]
    assert holders[0] == holders[2] and holders[1] == holders[3]


def test_the_reader_cannot_touch_the_bomb():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    _, reader = holder(engine, match, 0)
    with pytest.raises(ActionError):
        engine.dispatch(match, reader, "input", {"value": 0})
    assert match.state["strikes"] == 0, "a refused action is not a mistake"


# --- redaction --------------------------------------------------------------
def test_nobody_ever_holds_both_halves_of_a_live_module():
    engine, match, a, b = make_match(modules=3)
    arm(engine, match, a, b)
    for viewer in (a, b):
        for module in engine.public_state(match, viewer)["modules"]:
            if module["solved"]:
                continue
            assert (module["view"] is None) != (module["manual"] is None), \
                "exactly one half per person per module"


def test_the_answer_is_never_in_the_projection():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    for viewer in (a, b):
        assert "answer" not in str(engine.public_state(match, viewer))


def test_a_solved_module_opens_both_halves_so_you_can_compare():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    solve_current(engine, match)
    first = engine.public_state(match, a)["modules"][0]
    assert first["solved"] is True
    assert first["view"] and first["manual"]


def test_an_explosion_opens_the_whole_bomb():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    who, _ = holder(engine, match, 0)
    wrong = (match.state["modules"][0]["answer"] + 1) % 4
    for _ in range(MAX_STRIKES):
        engine.dispatch(match, who, "input", {"value": wrong})

    assert match.state["boom"] is True
    for module in engine.public_state(match, a)["modules"]:
        assert module["view"] and module["manual"]


# --- strikes and the fuse ---------------------------------------------------
def test_three_mistakes_and_it_goes_off():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    who, _ = holder(engine, match, 0)
    wrong = (match.state["modules"][0]["answer"] + 1) % 4

    for expected in range(1, MAX_STRIKES):
        outcome = engine.dispatch(match, who, "input", {"value": wrong})
        assert match.state["strikes"] == expected
        assert outcome.finished is False

    outcome = engine.dispatch(match, who, "input", {"value": wrong})
    assert outcome.finished is True
    assert match.state["boom"] is True


def test_defusing_every_module_finishes_the_match():
    engine, match, a, b = make_match(modules=3)
    arm(engine, match, a, b)
    outcome = None
    for _ in range(3):
        outcome = solve_current(engine, match)
    assert match.state["defused"] is True
    assert outcome.finished is True


def test_the_deadline_is_the_servers_and_a_late_move_explodes(monkeypatch):
    engine, match, a, b = make_match(seconds=60)
    arm(engine, match, a, b)
    late = datetime.now(timezone.utc) + timedelta(seconds=61)
    monkeypatch.setattr(DefuseEngine, "_now", staticmethod(lambda: late))

    who, _ = holder(engine, match, 0)
    outcome = engine.dispatch(match, who, "input", {"value": match.state["modules"][0]["answer"]})
    assert match.state["boom"] is True, "a correct move after the fuse still explodes"
    assert outcome.finished is True


def test_check_refuses_to_explode_a_bomb_that_still_has_time():
    engine, match, a, b = make_match(seconds=600)
    arm(engine, match, a, b)
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "check", {})
    assert match.state["boom"] is False


def test_check_settles_a_burnt_out_fuse(monkeypatch):
    engine, match, a, b = make_match(seconds=30)
    arm(engine, match, a, b)
    monkeypatch.setattr(DefuseEngine, "_now",
                        staticmethod(lambda: datetime.now(timezone.utc) + timedelta(minutes=5)))
    outcome = engine.dispatch(match, b, "check", {})
    assert outcome.finished is True
    assert match.state["boom"] is True


# --- results ----------------------------------------------------------------
def test_a_co_op_has_no_winner_only_two_outcomes():
    engine, match, a, b = make_match(modules=2)
    arm(engine, match, a, b)
    for _ in range(2):
        solve_current(engine, match)

    rows = engine.results(match)
    assert {row["outcome"] for row in rows} == {"win"}
    assert len(rows) == 2
    assert rows[0]["score"] == rows[1]["score"], "you win together or not at all"


def test_losing_together_scores_nothing_for_either():
    engine, match, a, b = make_match()
    arm(engine, match, a, b)
    who, _ = holder(engine, match, 0)
    wrong = (match.state["modules"][0]["answer"] + 1) % 4
    for _ in range(MAX_STRIKES):
        engine.dispatch(match, who, "input", {"value": wrong})

    rows = engine.results(match)
    assert {row["outcome"] for row in rows} == {"loss"}
    assert all(row["score"] == 0 for row in rows)


def test_a_clean_defusal_scores_more_than_a_messy_one():
    def play(strikes):
        engine, match, a, b = make_match(modules=2)
        arm(engine, match, a, b)
        who, _ = holder(engine, match, 0)
        wrong = (match.state["modules"][0]["answer"] + 1) % 4
        for _ in range(strikes):
            engine.dispatch(match, who, "input", {"value": wrong})
        for _ in range(2):
            solve_current(engine, match)
        return engine.results(match)[0]["score"]

    assert play(0) > play(2)
