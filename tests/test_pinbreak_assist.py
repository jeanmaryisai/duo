"""Machine assist: the engine grades, but only if both partners asked for it.

The whole app is built on "the players do the reasoning" — so handing the
counting to the machine has to be a deliberate, mutual choice, never
something one person can switch on for both.
"""
from __future__ import annotations

import types

import pytest

from apps.games.core.engine import ActionError
from apps.games.pinbreak.engine import PinBreakEngine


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


def make_match(length=4):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1,
        config={"length": length, "repeats": True, "history": "full", "max_attempts": None},
        state={},
    )
    engine = PinBreakEngine()
    match.state = engine.initial_state(match)
    engine.dispatch(match, a, "lock", {"code": "1234"})
    engine.dispatch(match, b, "lock", {"code": "5678"})
    return engine, match, a, b


def test_assist_needs_both_partners():
    engine, match, a, b = make_match()
    assert engine.public_state(match, a)["assist"] is False

    engine.dispatch(match, a, "assist", {"on": True})
    assert engine.public_state(match, a)["assist"] is False, "one vote must not be enough"

    engine.dispatch(match, b, "assist", {"on": True})
    assert engine.public_state(match, a)["assist"] is True


def test_without_assist_the_owner_supplies_the_marks():
    engine, match, a, b = make_match()
    # a guesses at b's code 5678; b is the one who marks it.
    engine.dispatch(match, a, "attempt", {"code": "5000"})
    engine.dispatch(match, b, "judge", {"exact": 1, "misplaced": 0})
    assert match.state["lanes"]["2"]["attempts"][-1]["exact"] == 1

    # and a count that cannot exist is refused
    engine.dispatch(match, b, "attempt", {"code": "1111"})
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "judge", {"exact": 3, "misplaced": 1})


def test_with_assist_the_engine_grades_and_ignores_typed_counts():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})

    # b's secret is 5678; guessing 5687 is 2 exact (5,6) + 2 misplaced (7,8).
    # Nobody is asked to mark it: the machine does, and nothing in the payload
    # can talk it out of that.
    engine.dispatch(match, a, "attempt", {"code": "5687", "exact": 9, "misplaced": 9})
    row = match.state["lanes"]["2"]["attempts"][-1]
    assert (row["exact"], row["misplaced"]) == (2, 2)


def test_assist_can_be_switched_back_off():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": False})
    assert engine.public_state(match, a)["assist"] is False
