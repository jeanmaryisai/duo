"""One game at a time, and leaving one ends it.

Two half-played matches sitting in a room are two things nobody comes back to.
So a duo may only have one open match, and quitting is a forfeit that erases
it — which is also what stops "one at a time" from becoming a lock you cannot
get out of.
"""
from __future__ import annotations

import pytest

from apps.games.core.engine import ActionError
from apps.games.core.models import Match, MatchEvent
from apps.games.core.services import abandon_match, create_match
from tests.support import make_complete_couple, make_user

pytestmark = pytest.mark.django_db


def test_a_second_game_is_refused_while_one_is_open():
    couple, a, b = make_complete_couple()
    create_match(couple, a, "numberduel")

    with pytest.raises(ActionError) as excinfo:
        create_match(couple, b, "pinbreak")
    assert "déjà une partie" in str(excinfo.value)


def test_the_refusal_names_the_game_you_are_already_in():
    couple, a, b = make_complete_couple()
    create_match(couple, a, "discs")
    with pytest.raises(ActionError) as excinfo:
        create_match(couple, a, "mirror")
    assert "Disques" in str(excinfo.value)


def test_leaving_erases_the_match_entirely():
    couple, a, b = make_complete_couple()
    match = create_match(couple, a, "numberduel")
    assert MatchEvent.objects.filter(match=match).exists()

    abandon_match(match.pk, a)

    assert not Match.objects.filter(pk=match.pk).exists()
    assert not MatchEvent.objects.filter(match_id=match.pk).exists(), "events go too"


def test_leaving_frees_the_room_for_a_new_game():
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "numberduel")
    abandon_match(first.pk, a)

    second = create_match(couple, b, "pinbreak")
    assert second.pk != first.pk


def test_either_partner_may_leave_not_just_the_one_who_started_it():
    couple, a, b = make_complete_couple()
    match = create_match(couple, a, "numberduel")
    abandon_match(match.pk, b)
    assert not Match.objects.filter(pk=match.pk).exists()


def test_a_stranger_cannot_end_your_game():
    couple, a, b = make_complete_couple()
    match = create_match(couple, a, "numberduel")
    stranger = make_user("Nobody")

    from django.core.exceptions import PermissionDenied
    with pytest.raises(PermissionDenied):
        abandon_match(match.pk, stranger)
    assert Match.objects.filter(pk=match.pk).exists()


def test_a_finished_game_does_not_block_the_next_one():
    """Only *live* matches count — a finished one is history, not a queue."""
    couple, a, b = make_complete_couple()
    first = create_match(couple, a, "numberduel")
    first.finish()

    second = create_match(couple, a, "pinbreak")
    assert second.pk != first.pk


def test_each_duo_has_its_own_one_game():
    """The limit is per couple; another duo's match must not block yours."""
    couple_one, a, _ = make_complete_couple()
    couple_two, c, _ = make_complete_couple()
    create_match(couple_one, a, "numberduel")

    other = create_match(couple_two, c, "numberduel")
    assert other.couple_id == couple_two.pk
