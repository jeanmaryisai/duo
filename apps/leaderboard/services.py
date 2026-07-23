"""Standings.

Everything is derived from MatchScore rows, so there is no second source of
truth to keep in sync. Two boards exist: the one that matters (you two,
head to head) and the one for bragging (everyone).
"""
from __future__ import annotations

from django.db.models import Avg, Count, Q, Sum

from apps.games.core.models import MatchScore
from apps.games.core.registry import registry


def head_to_head(couple, game: str | None = None) -> list[dict]:
    qs = MatchScore.objects.filter(match__couple=couple)
    if game:
        qs = qs.filter(match__game=game)
    rows = (
        qs.values("user_id")
        .annotate(
            played=Count("id"),
            wins=Count("id", filter=Q(outcome="win")),
            draws=Count("id", filter=Q(outcome="draw")),
            points=Sum("points"),
        )
        .order_by("-points")
    )
    members = {u.pk: u for u in couple.members()}
    return [
        {
            "user": members.get(row["user_id"]),
            "played": row["played"],
            "wins": row["wins"],
            "draws": row["draws"],
            "losses": row["played"] - row["wins"] - row["draws"],
            "points": row["points"] or 0,
        }
        for row in rows
        if row["user_id"] in members
    ]


def per_game_breakdown(couple) -> list[dict]:
    out = []
    for spec in registry.all():
        rows = head_to_head(couple, spec.slug)
        if any(r["played"] for r in rows):
            out.append({"spec": spec, "rows": rows})
    return out


def global_players(limit: int = 25) -> list[dict]:
    return list(
        MatchScore.objects.values("user_id", "user__display_name", "user__mascot_skin")
        .annotate(
            played=Count("id"),
            wins=Count("id", filter=Q(outcome="win")),
            # Avg must be resolved before `points` shadows the field name.
            avg=Avg("points"),
            points=Sum("points"),
        )
        .order_by("-points")[:limit]
    )


def global_couples(limit: int = 25) -> list[dict]:
    return list(
        MatchScore.objects.values("match__couple_id", "match__couple__name")
        .annotate(played=Count("match_id", distinct=True), points=Sum("points"))
        .order_by("-points")[:limit]
    )


def recent_form(couple, limit: int = 10) -> list[dict]:
    scores = (
        MatchScore.objects.filter(match__couple=couple)
        .select_related("match", "user")
        .order_by("-created_at")[: limit * 2]
    )
    seen, out = set(), []
    for score in scores:
        if score.match_id in seen:
            continue
        seen.add(score.match_id)
        out.append({"match": score.match, "winner": score.match.winner})
    return out[:limit]
