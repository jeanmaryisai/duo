"""Miroir. The rules are simple; the redaction is the part worth pinning down.

Nobody may see the other side's cells before the reveal, and the person
describing must still get *some* live signal or the game looks frozen. Those
two requirements pull against each other, so they get tests.
"""
from __future__ import annotations

import types
from datetime import datetime, timedelta, timezone

import pytest

from apps.games.core.engine import ActionError
from apps.games.mirror.engine import MirrorEngine
from apps.games.mirror.grid import blank, clean, compare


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


SIZE = 4


def make_match(size=SIZE, colors=3, budget=16, peek=2, peeks=1):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1,
        config={"size": size, "colors": colors, "budget": budget,
                "peek": peek, "peeks": peeks},
        state={},
    )
    engine = MirrorEngine()
    match.state = engine.initial_state(match)
    return engine, match, a, b


def drawing(*indices, size=SIZE, color=1):
    cells = blank(size)
    for index in indices:
        cells[index] = color
    return cells


def start(engine, match, a, b):
    engine.dispatch(match, a, "lock", {"cells": drawing(0, 1, 2)})
    engine.dispatch(match, b, "lock", {"cells": drawing(5, 6)})


# --- the grid ---------------------------------------------------------------
def test_a_grid_of_the_wrong_size_is_refused():
    with pytest.raises(ValueError):
        clean([0] * 5, SIZE, 3)


def test_an_unknown_colour_is_refused():
    with pytest.raises(ValueError):
        clean(drawing(0, color=99), SIZE, 3)


def test_booleans_are_not_colours():
    """`True == 1` in Python, so a JSON `true` would otherwise sneak through as
    a valid colour index."""
    cells = blank(SIZE)
    cells[0] = True
    with pytest.raises(ValueError):
        clean(cells, SIZE, 3)


def test_a_perfect_copy_scores_a_hundred():
    original = drawing(0, 1, 5)
    assert compare(original, list(original))["score"] == 100
    assert compare(original, list(original))["wrong"] == []


def test_shape_ignores_the_cases_both_left_empty():
    """A near-blank canvas must not score 90% just for being blank in the right
    places — `shape` is the honest number for a sparse drawing."""
    original = drawing(0)
    copy = drawing(1)
    result = compare(original, copy)
    assert result["score"] > result["shape"]
    assert result["shape"] == 0
    assert result["wrong"] == [0, 1]


# --- flow -------------------------------------------------------------------
def test_an_empty_drawing_cannot_be_locked():
    engine, match, a, b = make_match()
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "lock", {"cells": blank(SIZE)})


def test_the_game_starts_once_both_are_locked():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "lock", {"cells": drawing(0)})
    assert match.state["started"] is False
    engine.dispatch(match, b, "lock", {"cells": drawing(1)})
    assert match.state["started"] is True


def test_you_cannot_sketch_before_both_drawings_are_locked():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "lock", {"cells": drawing(0)})
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "sketch", {"cells": drawing(3)})


def test_handing_in_twice_is_refused():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, a, "submit", {"cells": drawing(5, 6)})
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "submit", {"cells": drawing(5)})


def test_the_match_finishes_when_both_copies_are_in():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    first = engine.dispatch(match, a, "submit", {"cells": drawing(5, 6)})
    assert first.finished is False
    second = engine.dispatch(match, b, "submit", {"cells": drawing(0, 1, 2)})
    assert second.finished is True


# --- redaction --------------------------------------------------------------
def test_the_copier_never_receives_the_original_before_handing_in():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    # a is copying b's lane (lane "2").
    assert engine.public_state(match, a)["lanes"]["2"]["cells"] is None
    engine.dispatch(match, a, "submit", {"cells": drawing(5, 6)})
    assert engine.public_state(match, a)["lanes"]["2"]["cells"] == drawing(5, 6)


def test_the_describer_sees_a_count_but_never_the_copy():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, b, "sketch", {"cells": drawing(0, 1)})

    mine = engine.public_state(match, a)["lanes"]["1"]
    assert mine["copy"] is None, "the copy in progress must stay hidden"
    assert mine["copy_filled"] == 2, "but its size is the live signal that work is happening"


def test_the_copier_gets_their_own_draft_back():
    """A reload in the middle of a ten-minute drawing must not lose it."""
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, a, "sketch", {"cells": drawing(5)})
    assert engine.public_state(match, a)["lanes"]["2"]["copy"] == drawing(5)


# --- paint budget -----------------------------------------------------------
def test_you_cannot_spend_more_paint_than_you_have():
    engine, match, a, b = make_match(budget=3)
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "lock", {"cells": drawing(0, 1, 2, 3)})
    engine.dispatch(match, a, "lock", {"cells": drawing(0, 1, 2)})
    assert match.state["lanes"]["1"]["locked"] is True


def test_the_budget_applies_to_the_copy_too():
    engine, match, a, b = make_match(budget=3)
    engine.dispatch(match, a, "lock", {"cells": drawing(0)})
    engine.dispatch(match, b, "lock", {"cells": drawing(1)})
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "sketch", {"cells": drawing(0, 1, 2, 3)})


# --- the look ---------------------------------------------------------------
def test_a_look_shows_the_drawing_and_then_stops_showing_it(monkeypatch):
    """The window is the server's. When it closes the cells are not merely
    hidden in the UI — they stop being sent at all."""
    engine, match, a, b = make_match(peek=2)
    start(engine, match, a, b)

    assert engine.public_state(match, a)["lanes"]["2"]["cells"] is None
    engine.dispatch(match, a, "peek", {})
    assert engine.public_state(match, a)["lanes"]["2"]["cells"] == drawing(5, 6)

    later = datetime.now(timezone.utc) + timedelta(seconds=3)
    monkeypatch.setattr(MirrorEngine, "_now", staticmethod(lambda: later))
    assert engine.public_state(match, a)["lanes"]["2"]["cells"] is None


def test_a_look_is_rationed(monkeypatch):
    engine, match, a, b = make_match(peek=2, peeks=1)
    start(engine, match, a, b)
    engine.dispatch(match, a, "peek", {})

    # Not while one is already open…
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "peek", {})

    # …and not again once it has closed, when only one was allowed.
    later = datetime.now(timezone.utc) + timedelta(seconds=3)
    monkeypatch.setattr(MirrorEngine, "_now", staticmethod(lambda: later))
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "peek", {})


def test_a_second_look_is_allowed_when_the_mode_says_so(monkeypatch):
    engine, match, a, b = make_match(peek=2, peeks=2)
    start(engine, match, a, b)
    engine.dispatch(match, a, "peek", {})

    later = datetime.now(timezone.utc) + timedelta(seconds=3)
    monkeypatch.setattr(MirrorEngine, "_now", staticmethod(lambda: later))
    engine.dispatch(match, a, "peek", {})
    assert engine.public_state(match, a)["lanes"]["2"]["peeks_left"] == 0


def test_looking_at_your_own_drawing_is_not_a_thing():
    """`peek` always opens the *opponent's* lane, so it can never spend a look
    on something you can already see."""
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, a, "peek", {})
    assert match.state["lanes"]["2"]["peeks"] == 1
    assert match.state["lanes"]["1"]["peeks"] == 0


def test_the_person_being_copied_never_gets_a_look_at_the_copy():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, a, "peek", {})
    assert engine.public_state(match, b)["lanes"]["2"]["copy"] is None


def test_you_cannot_look_after_handing_in():
    engine, match, a, b = make_match(peeks=3)
    start(engine, match, a, b)
    engine.dispatch(match, a, "submit", {"cells": drawing(5)})
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "peek", {})


def test_results_reward_the_closer_copy():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, a, "submit", {"cells": drawing(5, 6)})       # perfect
    engine.dispatch(match, b, "submit", {"cells": drawing(0)})          # partial

    rows = {row["user_id"]: row for row in engine.results(match)}
    assert rows[1]["outcome"] == "win"
    assert rows[2]["outcome"] == "loss"
    assert rows[1]["score"] == 100
