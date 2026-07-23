"""Engine tests run without a database: a Match is just an object with
`state`, `config` and a couple. That is the payoff of keeping engines pure.
"""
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


def make_match(mode_config=None):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]),
        created_by_id=1,
        config={"min": 1, "max": 100, "hints": "direction", "history": "full", "max_attempts": None},
        state={},
        status="setup",
    )
    match.config.update(mode_config or {})
    match.state = NumberDuelEngine().initial_state(match)
    return match, a, b


def test_both_locks_start_the_match():
    engine = NumberDuelEngine()
    match, a, b = make_match()
    engine.dispatch(match, a, "lock", {"value": 42})
    assert match.state["started"] is False
    engine.dispatch(match, b, "lock", {"value": 7})
    assert match.state["started"] is True
    assert match.state["turn"] == 1


def test_engine_never_grades_an_attempt():
    """A wrong verdict is accepted during play. Honesty is the players' job;
    the audit only reports it afterwards."""
    engine = NumberDuelEngine()
    match, a, b = make_match()
    engine.dispatch(match, a, "lock", {"value": 42})
    engine.dispatch(match, b, "lock", {"value": 7})
    engine.dispatch(match, a, "attempt", {"value": 50, "verdict": "higher"})  # a lie: 7 < 50
    lane = match.state["lanes"]["2"]
    assert lane["attempts"][0]["verdict"] == "higher"
    assert engine.audit(lane) == [{"index": 1, "n": 50, "verdict": "higher"}]


def test_turn_alternates():
    engine = NumberDuelEngine()
    match, a, b = make_match()
    engine.dispatch(match, a, "lock", {"value": 42})
    engine.dispatch(match, b, "lock", {"value": 7})
    engine.dispatch(match, a, "attempt", {"value": 50, "verdict": "lower"})
    assert match.state["turn"] == 2
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "attempt", {"value": 20, "verdict": "lower"})


def test_binary_mode_rejects_direction_hints():
    engine = NumberDuelEngine()
    match, a, b = make_match({"hints": "binary"})
    engine.dispatch(match, a, "lock", {"value": 42})
    engine.dispatch(match, b, "lock", {"value": 7})
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "attempt", {"value": 50, "verdict": "higher"})


def test_guesser_cannot_see_the_secret_before_reveal():
    engine = NumberDuelEngine()
    match, a, b = make_match()
    engine.dispatch(match, a, "lock", {"value": 42})
    engine.dispatch(match, b, "lock", {"value": 7})
    view = engine.public_state(match, a)
    assert view["lanes"]["1"]["secret"] == 42
    assert view["lanes"]["2"]["secret"] is None


def test_memory_mode_hides_the_ledger_from_the_guesser():
    engine = NumberDuelEngine()
    match, a, b = make_match({"history": "hidden"})
    engine.dispatch(match, a, "lock", {"value": 42})
    engine.dispatch(match, b, "lock", {"value": 7})
    engine.dispatch(match, a, "attempt", {"value": 50, "verdict": "lower"})
    assert engine.public_state(match, a)["lanes"]["2"]["attempts"] == []
    assert engine.public_state(match, a)["lanes"]["2"]["attempt_count"] == 1
