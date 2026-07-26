"""Playing that again.

The button lives on the finished board, which means *both* of you are looking
at it, which means both of you will press it. So the interesting cases here are
not "does it make a match" — they are the two thumbs racing, and the ways a
rematch must not become a way around the one-game-at-a-time rule.
"""
from __future__ import annotations

import pytest
from django.core.exceptions import PermissionDenied

from apps.games.core.engine import ActionError
from apps.games.core.models import Match
from apps.games.core.services import create_match, rematch
from tests.support import make_complete_couple, make_user

pytestmark = pytest.mark.django_db


def test_a_rematch_keeps_the_game_the_mode_and_the_dials():
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "mirror", "silhouette", {"size": 10, "budget": 25, "peek": 4})
    first.finish()

    again = rematch(first.pk, a)

    assert again.pk != first.pk
    assert (again.game, again.mode) == (first.game, first.mode)
    assert again.config == first.config


def test_both_partners_pressing_it_land_in_the_same_game():
    """The race that will actually happen. The second press must join, not fail
    against "you already have a game in progress"."""
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "numberduel")
    first.finish()

    mine = rematch(first.pk, a)
    theirs = rematch(first.pk, b)

    assert mine.pk == theirs.pk
    assert Match.objects.for_couple(couple).live().count() == 1


def test_pressing_it_twice_yourself_does_not_pile_up_matches():
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "discs")
    first.finish()

    assert rematch(first.pk, a).pk == rematch(first.pk, a).pk
    assert Match.objects.for_couple(couple).live().count() == 1


def test_a_game_still_being_played_cannot_be_rematched():
    """Otherwise "Rejouer" would be a second way to start a match while one is
    open — the exact thing the one-game rule exists to prevent."""
    couple, a, b = make_complete_couple()
    live = create_match(couple, a, "numberduel")

    with pytest.raises(ActionError) as excinfo:
        rematch(live.pk, a)
    assert "pas terminée" in str(excinfo.value)


def test_a_rematch_will_not_barge_past_a_different_game():
    """A finished chess board is no licence to start a ninth match. If the duo
    has since begun something else, the ordinary refusal stands."""
    couple, a, b = make_complete_couple()
    finished = create_match(couple, a, "numberduel")
    finished.finish()
    create_match(couple, b, "pinbreak")

    with pytest.raises(ActionError) as excinfo:
        rematch(finished.pk, a)
    assert "déjà une partie" in str(excinfo.value)


def test_the_finished_match_is_kept_as_the_record():
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "numberduel")
    first.finish()
    rematch(first.pk, a)
    assert Match.objects.filter(pk=first.pk, status="finished").exists()


def test_a_stranger_cannot_rematch_your_game():
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "numberduel")
    first.finish()

    with pytest.raises(PermissionDenied):
        rematch(first.pk, make_user("Nobody"))
    assert Match.objects.for_couple(couple).live().count() == 0
