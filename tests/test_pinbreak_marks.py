"""Per-case feedback and the word alphabet.

The feedback the players exchange is positional — "la troisième est bonne" —
so the engine records a verdict per case, not two totals. These tests pin the
repeat handling (the only genuinely subtle part), the digits/letters split,
and the fact that machine assist says exactly *where* a symbol is well placed.
"""
from __future__ import annotations

import types

import pytest

from apps.games.core.engine import ActionError
from apps.games.pinbreak.engine import PinBreakEngine
from apps.games.pinbreak.scoring import (
    counts_from_marks,
    grade,
    grade_marks,
    normalize,
)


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


def make_match(*, alphabet="digits", length=4, secrets=("1234", "5678")):
    a, b = FakeUser(1), FakeUser(2)
    match = types.SimpleNamespace(
        couple=FakeCouple([a, b]), created_by_id=1,
        config={"alphabet": alphabet, "length": length, "repeats": True,
                "history": "full", "max_attempts": None},
        state={},
    )
    engine = PinBreakEngine()
    match.state = engine.initial_state(match)
    engine.dispatch(match, a, "lock", {"code": secrets[0]})
    engine.dispatch(match, b, "lock", {"code": secrets[1]})
    return engine, match, a, b


# --- marking ---------------------------------------------------------------
@pytest.mark.parametrize(
    "secret,guess,expected",
    [
        ("1234", "1234", ["exact"] * 4),
        ("1234", "4321", ["near"] * 4),
        ("1234", "5678", ["absent"] * 4),
        # One 1 in the secret can only justify one mark, and the exact one wins.
        ("1123", "1111", ["exact", "exact", "absent", "absent"]),
        ("1111", "1234", ["exact", "absent", "absent", "absent"]),
        ("2211", "1122", ["near"] * 4),
    ],
)
def test_grade_marks_spends_each_symbol_once(secret, guess, expected):
    assert grade_marks(secret, guess) == expected


@pytest.mark.parametrize(
    "secret,guess",
    [("1234", "1234"), ("1122", "1212"), ("1123", "1111"), ("9876", "6789")],
)
def test_marks_and_counts_always_agree(secret, guess):
    """The two shapes of feedback are the same information — they must never
    disagree, or the ledger's totals would contradict its own squares."""
    assert counts_from_marks(grade_marks(secret, guess)) == grade(secret, guess)


def test_normalize_folds_accents_and_case():
    assert normalize(" école ") == "ECOLE"
    assert normalize("Étoilé") == "ETOILE"


# --- the engine ------------------------------------------------------------
def play(engine, match, guesser, judge, code, marks):
    """One full turn: propose, then have the owner mark it."""
    engine.dispatch(match, guesser, "attempt", {"code": code})
    return engine.dispatch(match, judge, "judge", {"marks": marks})


def test_the_owner_of_the_secret_is_the_one_who_marks():
    """The whole point: only b can see b's code, so only b may judge a guess
    at it."""
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "attempt", {"code": "5087"})

    assert match.state["phase"] == "judge"
    assert match.state["turn"] == b.pk
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "judge", {"marks": ["exact"] * 4})

    engine.dispatch(match, b, "judge", {"marks": ["exact", "absent", "near", "near"]})
    row = match.state["lanes"]["2"]["attempts"][-1]
    assert row["marks"] == ["exact", "absent", "near", "near"]
    assert (row["exact"], row["misplaced"]) == (1, 2)


def test_the_guess_waits_where_its_judge_can_see_it():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "attempt", {"code": "5087"})
    pending = engine.public_state(match, b)["lanes"]["2"]["pending"]
    assert pending == {"code": "5087", "by": a.pk}


def test_after_judging_it_is_the_judges_turn_to_propose():
    engine, match, a, b = make_match()
    play(engine, match, a, b, "5087", ["exact", "absent", "near", "near"])
    assert match.state["turn"] == b.pk
    assert match.state["phase"] == "guess"


def test_you_cannot_propose_while_a_guess_is_waiting_to_be_marked():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "attempt", {"code": "5087"})
    with pytest.raises(ActionError):
        engine.dispatch(match, b, "attempt", {"code": "1234"})


def test_an_impossible_marking_is_refused():
    """Three cases right and a fourth "dedans" cannot happen on a 4-symbol
    secret: the only symbol left has nowhere else to be."""
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "attempt", {"code": "5679"})
    with pytest.raises(ActionError):
        engine.dispatch(match, b, "judge", {"marks": ["exact", "exact", "exact", "near"]})


def test_a_wrong_number_of_marks_is_refused():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "attempt", {"code": "5678"})
    with pytest.raises(ActionError):
        engine.dispatch(match, b, "judge", {"marks": ["exact"]})


def test_assist_says_exactly_which_cases_are_well_placed():
    engine, match, a, b = make_match()
    engine.dispatch(match, a, "assist", {"on": True})
    engine.dispatch(match, b, "assist", {"on": True})

    # b's secret is 5678. 5687 has 5 and 6 in place, 8 and 7 swapped.
    engine.dispatch(match, a, "attempt", {"code": "5687"})
    assert match.state["phase"] == "guess", "assist skips the marking step entirely"
    row = match.state["lanes"]["2"]["attempts"][-1]
    assert row["marks"] == ["exact", "exact", "near", "near"]


def test_audit_names_the_cases_that_were_mismarked():
    engine, match, a, b = make_match()
    # True marking of 5678 vs 5111 is exact/absent/absent/absent. b marks a lie.
    play(engine, match, a, b, "5111", ["absent", "near", "absent", "absent"])
    engine.dispatch(match, a, "concede", {})   # closes a's lane (b's secret)
    engine.dispatch(match, b, "reveal", {})
    audit = engine.public_state(match, a)["lanes"]["2"]["audit"]
    assert len(audit) == 1
    assert audit[0]["cases"] == [1, 2], "case 1 was under-marked, case 2 over-marked"


# --- words -----------------------------------------------------------------
def test_words_are_the_same_game_with_another_alphabet():
    engine, match, a, b = make_match(alphabet="letters", length=5,
                                     secrets=("chien", "école"))
    assert match.state["lanes"]["2"]["secret"] == "ECOLE"

    play(engine, match, a, b, "Écran", ["absent"] * 5)
    row = match.state["lanes"]["2"]["attempts"][-1]
    assert row["code"] == "ECRAN"


def test_a_word_of_the_wrong_length_is_refused():
    engine, match, a, b = make_match(alphabet="letters", length=5,
                                     secrets=("chien", "ecole"))
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "attempt", {"code": "chat"})


def test_digits_are_not_a_word():
    engine, match, a, b = make_match(alphabet="letters", length=5,
                                     secrets=("chien", "ecole"))
    with pytest.raises(ActionError):
        engine.dispatch(match, a, "attempt", {"code": "12345"})


def test_solving_a_word_closes_the_lane():
    engine, match, a, b = make_match(alphabet="letters", length=5,
                                     secrets=("chien", "ecole"))
    play(engine, match, a, b, "ecole", ["exact"] * 5)
    assert match.state["lanes"]["2"]["solved_in"] == 1
