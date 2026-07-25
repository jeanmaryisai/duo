"""Miroir. The rules are simple; the redaction is the part worth pinning down.

Nobody may see the other side's cells before the reveal, and the person
describing must still get *some* live signal or the game looks frozen. Those
two requirements pull against each other, so they get tests.
"""
from __future__ import annotations

import types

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


def make_match(size=SIZE, colors=3):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1,
        config={"size": size, "colors": colors}, state={},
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


def test_results_reward_the_closer_copy():
    engine, match, a, b = make_match()
    start(engine, match, a, b)
    engine.dispatch(match, a, "submit", {"cells": drawing(5, 6)})       # perfect
    engine.dispatch(match, b, "submit", {"cells": drawing(0)})          # partial

    rows = {row["user_id"]: row for row in engine.results(match)}
    assert rows[1]["outcome"] == "win"
    assert rows[2]["outcome"] == "loss"
    assert rows[1]["score"] == 100
