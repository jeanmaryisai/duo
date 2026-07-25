from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.couples.permissions import require_membership
from apps.couples.services import get_active_couple

from .engine import ActionError
from .models import Match
from .registry import registry
from .services import apply_action, create_match, state_for


@login_required
def room(request):
    couple = get_active_couple(request.user)
    if couple is None:
        return redirect("couples:pairing")
    return render(
        request,
        "games/room.html",
        {
            "games": registry.all(),
            "open_matches": Match.objects.for_couple(couple).live().select_related("created_by"),
            "recent": Match.objects.for_couple(couple).filter(status="finished")[:6],
        },
    )


@login_required
@require_POST
def start(request, slug):
    couple = get_active_couple(request.user)
    try:
        match = create_match(couple, request.user, slug, request.POST.get("mode") or None,
                             _config_from(request.POST))
    except (ActionError, KeyError) as exc:
        return render(request, "games/error.html", {"message": str(exc)}, status=400)
    return redirect("games:match", match_id=match.pk)


def _config_from(data) -> dict:
    """Whitelisted numeric knobs a setup form may override."""
    allowed = {"min", "max", "length", "max_attempts"}
    config = {}
    for key in allowed:
        if key in data and str(data[key]).strip():
            try:
                config[key] = int(data[key])
            except ValueError:
                continue
    _validate_config(config)
    return config


def _validate_config(config: dict) -> None:
    """Basic sanity bounds so a setup form cannot create a match that can
    never be unlocked (an empty [min, max] range, a zero-length code, or a
    zero/negative attempt cap)."""
    if "min" in config and "max" in config and config["min"] >= config["max"]:
        raise ActionError("Le minimum doit être plus petit que le maximum.")
    if "length" in config and config["length"] <= 0:
        raise ActionError("La longueur doit être positive.")
    if "max_attempts" in config and config["max_attempts"] <= 0:
        raise ActionError("Le nombre d'essais doit être positif.")


@login_required
def match_detail(request, match_id):
    match = get_object_or_404(Match.objects.select_related("couple"), pk=match_id)
    require_membership(request.user, match.couple)
    # Every game page gets the partner: skyduel's template names the other
    # pilot, and it is convenient context for the rest. It is None while the
    # duo is still incomplete, which the template must tolerate.
    return render(
        request,
        match.spec.template,
        {
            "match": match,
            "spec": match.spec,
            "partner": match.couple.partner_of(request.user),
            "bootstrap": state_for(match, request.user),
        },
    )


@login_required
@require_POST
def act(request, match_id):
    """HTTP fallback for the websocket action channel — same service, same
    validation. Useful when the socket drops or JS is unavailable."""
    import json

    body = json.loads(request.body or "{}")
    try:
        apply_action(match_id, request.user, body.get("action", ""), body.get("payload", {}))
    except ActionError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    except PermissionDenied as exc:
        return JsonResponse({"ok": False, "error": str(exc) or "Accès refusé."}, status=403)
    except Match.DoesNotExist:
        return JsonResponse({"ok": False, "error": "Partie introuvable."}, status=404)
    except Exception:  # noqa: BLE001 - mirrors handlers/match.py's broad catch; logged by Django
        return JsonResponse({"ok": False, "error": "Action refusée."}, status=400)
    match = Match.objects.get(pk=match_id)
    return JsonResponse({"ok": True, "match": state_for(match, request.user)})
