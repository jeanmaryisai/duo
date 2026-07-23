"""Match persistence.

Two things are stored: the live `state` blob owned by the engine, and an
append-only `MatchEvent` ledger. The ledger is the history the players read
during a game and the audit trail the reveal screen uses to check that the
hints they typed actually matched the secret.
"""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.couples.models import Couple

from .registry import registry


class MatchStatus(models.TextChoices):
    SETUP = "setup", "Préparation"
    LIVE = "live", "En cours"
    FINISHED = "finished", "Terminée"
    ABANDONED = "abandoned", "Abandonnée"


class MatchQuerySet(models.QuerySet):
    def live(self):
        return self.filter(status__in=[MatchStatus.SETUP, MatchStatus.LIVE])

    def for_couple(self, couple):
        return self.filter(couple=couple)


class Match(models.Model):
    couple = models.ForeignKey(Couple, related_name="matches", on_delete=models.CASCADE)
    game = models.CharField(max_length=32, db_index=True)
    mode = models.CharField(max_length=32, default="default")
    config = models.JSONField(default=dict)
    state = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=MatchStatus.choices, default=MatchStatus.SETUP)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="matches_created", on_delete=models.CASCADE
    )
    winner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, related_name="matches_won", on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    objects = MatchQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)
        indexes = [models.Index(fields=["couple", "game", "status"])]

    def __str__(self) -> str:
        return f"{self.spec.name} · {self.couple}"

    @property
    def spec(self):
        return registry.get(self.game)

    @property
    def engine(self):
        return self.spec.engine()

    @property
    def group_name(self) -> str:
        return f"match.{self.pk}"

    @property
    def is_open(self) -> bool:
        return self.status in {MatchStatus.SETUP, MatchStatus.LIVE}

    def next_seq(self) -> int:
        return (self.events.aggregate(models.Max("seq"))["seq__max"] or 0) + 1

    def finish(self, winner=None) -> None:
        self.status = MatchStatus.FINISHED
        self.winner = winner
        self.finished_at = timezone.now()
        self.save(update_fields=["status", "winner", "finished_at"])


class MatchEvent(models.Model):
    """Append-only. Never updated, never deleted."""

    match = models.ForeignKey(Match, related_name="events", on_delete=models.CASCADE)
    seq = models.PositiveIntegerField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="match_events"
    )
    kind = models.CharField(max_length=40)
    payload = models.JSONField(default=dict)
    audience = models.BigIntegerField(null=True, blank=True, help_text="null = both partners")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("seq",)
        constraints = [models.UniqueConstraint(fields=["match", "seq"], name="unique_event_seq")]

    def visible_to(self, user) -> bool:
        return self.audience is None or self.audience == user.pk


class MatchScore(models.Model):
    """One row per player per finished match — the leaderboard reads only this."""

    OUTCOMES = [("win", "Victoire"), ("loss", "Défaite"), ("draw", "Égalité")]

    match = models.ForeignKey(Match, related_name="scores", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="match_scores", on_delete=models.CASCADE)
    points = models.IntegerField(default=0)
    outcome = models.CharField(max_length=8, choices=OUTCOMES)
    detail = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["match", "user"], name="unique_score_per_player")]
