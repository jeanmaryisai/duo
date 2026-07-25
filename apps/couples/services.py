"""Pairing operations. Views stay thin; the rules live here."""
from __future__ import annotations

from django.db import transaction

from .models import Couple, Membership


class PairingError(Exception):
    """Raised with a message that is safe to show to the person."""


def get_active_couple(user) -> Couple | None:
    return Couple.objects.for_user(user).first()


@transaction.atomic
def create_couple(user, name: str = "") -> Couple:
    if get_active_couple(user):
        raise PairingError("Tu fais déjà partie d'un duo. Quitte-le avant d'en créer un autre.")
    couple = Couple.objects.create(name=name)
    Membership.objects.create(couple=couple, user=user)
    return couple


@transaction.atomic
def join_couple(user, code: str) -> Couple:
    code = (code or "").strip().upper()
    try:
        couple = Couple.objects.select_for_update().get(invite_code=code)
    except Couple.DoesNotExist as exc:
        raise PairingError("Ce code n'existe pas. Vérifie les lettres avec ton duo.") from exc

    if couple.has(user):
        return couple
    if get_active_couple(user):
        raise PairingError("Tu fais déjà partie d'un duo.")
    if couple.is_complete():
        raise PairingError("Ce duo est déjà complet — deux personnes, pas une de plus.")

    Membership.objects.create(couple=couple, user=user)
    _assign_opposite_ink(couple, user)
    couple.rotate_invite()  # a used code should not stay valid
    return couple


def _assign_opposite_ink(couple: Couple, joiner) -> None:
    """Give the two partners different colours.

    Every user defaults to `ink-one`, so without this both halves of a duo are
    raspberry and the whole colour system — whose lane, whose plane, whose
    chat bubble — stops telling you anything. The person who joins takes the
    colour the other one isn't using. It stays a preference: either of them
    can change it later in their profile.
    """
    partner = couple.partner_of(joiner)
    if partner is None or partner.ink != joiner.ink:
        return
    joiner.ink = "ink-two" if partner.ink == "ink-one" else "ink-one"
    joiner.save(update_fields=["ink"])


@transaction.atomic
def leave_couple(user) -> None:
    membership = Membership.objects.filter(user=user, left_at__isnull=True).first()
    if membership:
        membership.leave()
