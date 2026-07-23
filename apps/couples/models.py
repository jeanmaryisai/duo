"""The couple is the tenant of this app.

Every match, message and mascot event belongs to exactly one couple, and
every permission check in the codebase reduces to "is this user a member of
this couple". Keeping that rule in one place is what makes the rest of the
apps free of ownership logic.
"""
from __future__ import annotations

import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def _invite_code() -> str:
    # Unambiguous alphabet: no O/0, no I/1 — these get read out loud on a call.
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


class CoupleQuerySet(models.QuerySet):
    def for_user(self, user):
        return self.filter(memberships__user=user, memberships__left_at__isnull=True)


class Couple(models.Model):
    name = models.CharField(max_length=60, blank=True)
    invite_code = models.CharField(max_length=8, unique=True, default=_invite_code, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = CoupleQuerySet.as_manager()

    def __str__(self) -> str:
        return self.name or f"Couple {self.invite_code}"

    @property
    def group_name(self) -> str:
        """Channel-layer group shared by both partners for chat, mascots and matches."""
        return f"couple.{self.pk}"

    def members(self):
        return [m.user for m in self.memberships.filter(left_at__isnull=True).select_related("user")]

    def partner_of(self, user):
        return next((u for u in self.members() if u.pk != user.pk), None)

    def is_complete(self) -> bool:
        return self.memberships.filter(left_at__isnull=True).count() == 2

    def has(self, user) -> bool:
        return self.memberships.filter(user=user, left_at__isnull=True).exists()

    def rotate_invite(self) -> str:
        self.invite_code = _invite_code()
        self.save(update_fields=["invite_code"])
        return self.invite_code


class Membership(models.Model):
    couple = models.ForeignKey(Couple, related_name="memberships", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="memberships", on_delete=models.CASCADE)
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["couple", "user"],
                condition=models.Q(left_at__isnull=True),
                name="unique_active_membership",
            )
        ]

    def leave(self) -> None:
        self.left_at = timezone.now()
        self.save(update_fields=["left_at"])
