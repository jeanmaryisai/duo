"""Nombre juste can hand the "plus haut / plus bas" to the machine — but only
if both partners ask. Same rule as Code secret: one person must never be able
to change the game for the other."""
from __future__ import annotations

import types

import pytest

from apps.games.core.engine import ActionError
from apps.games.numberduel.engine import NumberDuelEngine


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


def make_match(hints="direction"):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1,
        config={"hints": hints, "history": "full", "min": 1, "max": 100, "max_attempts": None},
        state={},
    )
    engine = NumberDuelEngine()
    match.state = engine.initial_state(match)
    engine.dispatch(match, a, "lock", {"value": 42})
    engine.dispatch(match, b, "lock", {"value": 77})
    return engine, match, a, b


def test_assist_needs_both_partners():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    assert engine.public_state(match, a)["assist"] is False
    engine.dispatch(match, b, "assist", {"on": True})
    assert engine.public_state(match, a)["assist"] is True


def test_without_assist_a_verdict_is_required():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "attempt", {"value": 50})


def test_with_assist_the_machine_answers():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})

    # b's number is 77, so 50 is too low.
    engine.dispatch(match, a, "attempt", {"value": 50, "verdict": "lower"})
    assert match.state["lanes"]["2"]["attempts"][-1]["verdict"] == "higher", \
        "the machine must overrule the verdict typed in the payload"


def test_with_assist_a_binary_mode_still_only_says_yes_or_no():
    engine, match, a, b = make_match(hints="binary")
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})
    engine.dispatch(match, a, "attempt", {"value": 50})
    assert match.state["lanes"]["2"]["attempts"][-1]["verdict"] == "miss"


def test_with_assist_a_correct_guess_solves_the_lane():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})
    engine.dispatch(match, a, "attempt", {"value": 77})
    assert match.state["lanes"]["2"]["solved_in"] == 1


def test_assist_removes_the_audit_because_there_is_nothing_to_audit():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})
    engine.dispatch(match, a, "attempt", {"value": 77})   # solves b's lane
    engine.dispatch(match, b, "reveal", {})
    assert engine.public_state(match, a)["lanes"]["2"]["audit"] is None
