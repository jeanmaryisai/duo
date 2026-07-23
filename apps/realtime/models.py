"""Chat persistence.

Messages are kept; mascot movement is not. A mascot walking across the screen
is presence, not history — it belongs on the wire and nowhere else.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models

from apps.couples.models import Couple


class Message(models.Model):
    class Kind(models.TextChoices):
        TEXT = "text", "Texte"
        EMOTE = "emote", "Émoji"
        SYSTEM = "system", "Système"

    couple = models.ForeignKey(Couple, related_name="messages", on_delete=models.CASCADE)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, related_name="messages", on_delete=models.SET_NULL
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TEXT)
    body = models.TextField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
        indexes = [models.Index(fields=["couple", "-created_at"])]

    def serialize(self) -> dict:
        return {
            "id": self.pk,
            "author": self.author_id,
            "kind": self.kind,
            "body": self.body,
            "at": self.created_at.isoformat(),
            "reactions": [r.serialize() for r in self.reactions.all()],
        }


class Reaction(models.Model):
    message = models.ForeignKey(Message, related_name="reactions", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    emoji = models.CharField(max_length=8)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["message", "user", "emoji"], name="unique_reaction")
        ]

    def serialize(self) -> dict:
        return {"emoji": self.emoji, "user": self.user_id}
