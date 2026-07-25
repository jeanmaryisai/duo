"""Who is playing.

There are no accounts in duo. Opening the site makes you a player: the
session gets a row here, you pick a name and a mascot, and that is the whole
identity system. No email, no password, no login screen — a room code is the
only thing that grants access to anything.

This is still the model `AUTH_USER_MODEL` points at, which is deliberate: every
foreign key in the project (a match's creator, a message's author, a room
membership) keeps working untouched. What changed is that nothing
authenticates — `PlayerMiddleware` attaches the session's player as
`request.user`, so the rest of the codebase reads exactly as before.
"""
from __future__ import annotations

import secrets

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

#: Nice-looking defaults so a brand-new player is never "Joueur 4821".
ADJECTIVES = ("Rapide", "Malin", "Rusé", "Doux", "Vif", "Calme", "Fier", "Joyeux")
ANIMALS = ("Renard", "Chat", "Lapin", "Panda", "Hibou", "Loutre", "Cerf", "Corbeau")


def random_display_name() -> str:
    return f"{secrets.choice(ADJECTIVES)} {secrets.choice(ANIMALS)}"


def _handle() -> str:
    """Opaque per-session identifier. Not shown anywhere, never typed."""
    return secrets.token_urlsafe(16)


class MascotSkin(models.TextChoices):
    CAT = "cat", _("Chat")
    FOX = "fox", _("Renard")
    BUN = "bunny", _("Lapin")
    FROG = "frog", _("Grenouille")
    PANDA = "panda", _("Panda")
    OWL = "owl", _("Hibou")


class MascotStyle(models.TextChoices):
    """A second axis so a mascot is not just "the cat" — everyone can make
    theirs look like them without needing a full avatar editor."""

    NEUTRAL = "neutral", _("Neutre")
    BOW = "bow", _("Nœud")
    FLOWER = "flower", _("Fleur")
    CAP = "cap", _("Casquette")
    GLASSES = "glasses", _("Lunettes")
    CROWN = "crown", _("Couronne")


class User(AbstractUser):
    # Nothing to log in with: these three are what AbstractUser uses for
    # authentication and duo has none.
    username = None
    email = None
    password = None

    handle = models.CharField(max_length=32, unique=True, default=_handle, editable=False)
    display_name = models.CharField(max_length=40, blank=True)

    mascot_skin = models.CharField(max_length=16, choices=MascotSkin.choices, default=MascotSkin.CAT)
    mascot_style = models.CharField(max_length=16, choices=MascotStyle.choices, default=MascotStyle.NEUTRAL)
    # Stored as a CSS custom-property name, not a raw hex, so the palette stays
    # owned by the stylesheet and a redesign never touches the database.
    ink = models.CharField(max_length=16, default="ink-one")

    USERNAME_FIELD = "handle"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        ordering = ("id",)

    def __str__(self) -> str:
        return self.display_name or f"Joueur {self.pk}"

    @property
    def short_name(self) -> str:
        return self.display_name or f"Joueur {self.pk}"

    @property
    def is_authenticated(self) -> bool:
        """Every visitor is a real player row, so nothing in Django or Channels
        should ever treat them as anonymous."""
        return True
