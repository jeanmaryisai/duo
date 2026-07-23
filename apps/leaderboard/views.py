from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.couples.services import get_active_couple

from . import services


@login_required
def board(request):
    couple = get_active_couple(request.user)
    return render(
        request,
        "leaderboard/board.html",
        {
            "duo_rows": services.head_to_head(couple) if couple else [],
            "per_game": services.per_game_breakdown(couple) if couple else [],
            "form": services.recent_form(couple) if couple else [],
            "players": services.global_players(),
            "couples": services.global_couples(),
        },
    )
