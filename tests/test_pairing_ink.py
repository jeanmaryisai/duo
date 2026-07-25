"""The two partners must not end up the same colour.

Every user's `ink` defaults to `ink-one`, so joining has to hand the second
person the other colour — otherwise both mascots, both lanes and both planes
are raspberry and the colour system stops carrying any information.
"""
from __future__ import annotations

import pytest

from apps.accounts.models import User
from apps.couples.services import create_couple, join_couple

pytestmark = pytest.mark.django_db


def _user(name: str) -> User:
    return User.objects.create(display_name=name)


def test_joining_partner_takes_the_other_ink():
    a, b = _user("A"), _user("B")
    couple = create_couple(a)
    join_couple(b, couple.invite_code)

    b.refresh_from_db()
    assert a.ink == "ink-one"
    assert b.ink == "ink-two"


def test_an_explicit_choice_is_left_alone():
    """Ink is a preference. If the joiner already differs from their partner,
    joining must not overwrite what they picked."""
    a, b = _user("A"), _user("B")
    b.ink = "ink-two"
    b.save(update_fields=["ink"])

    couple = create_couple(a)
    join_couple(b, couple.invite_code)

    b.refresh_from_db()
    assert b.ink == "ink-two"
