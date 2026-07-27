from contextlib import suppress

from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.couples.permissions import require_membership
from apps.couples.services import get_active_couple

from .engine import ActionError
from .models import Match
from .registry import registry
from .services import abandon_match, apply_action, create_match, rematch, state_for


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
            # What each mode sets, so the setup dials can follow the mode you
            # pick instead of quietly overriding it — see room.js::mountSetupDials.
            "mode_configs": {
                spec.slug: {mode.slug: mode.config for mode in spec.modes}
                for spec in registry.all()
            },
        },
    )


@require_POST
def start(request, slug):
    couple = get_active_couple(request.user)
    try:
        spec = registry.get(slug)
        match = create_match(couple, request.user, slug, request.POST.get("mode") or None,
                             _config_from(spec, request.POST))
    except (ActionError, KeyError) as exc:
        return render(request, "games/error.html", {"message": str(exc)}, status=400)
    return redirect("games:match", match_id=match.pk)


def _config_from(spec, data) -> dict:
    """The knobs this particular game declared, read off the setup form.

    A game's own `options` are the whitelist: a key no game asked for cannot be
    written into `Match.config` at all, and a value outside a declared range is
    clamped rather than trusted. That keeps a hand-made POST from creating a
    match that can never be finished (a zero-length code, a 400×400 grid).
    """
    config: dict = {}
    for option in spec.options:
        raw = data.get(option.key)
        if raw is None or not str(raw).strip():
            continue
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        config[option.key] = max(option.minimum, min(option.maximum, value))
    return config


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


@require_POST
def leave(request, match_id):
    """Quit a game. It ends for both partners and is erased."""
    # Already gone is not an error: the room is where they wanted to end up.
    with suppress(Match.DoesNotExist):
        abandon_match(match_id, request.user)
    return redirect("games:room")


@require_POST
def again(request, match_id):
    """Rematch: the same game with the same dials, straight off the final board."""
    try:
        match = rematch(match_id, request.user)
    except Match.DoesNotExist:
        return redirect("games:room")
    except ActionError as exc:
        return render(request, "games/error.html", {"message": str(exc)}, status=400)
    return redirect("games:match", match_id=match.pk)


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
    # Last resort. A bug in a game engine must come back as a refused action the
    # player can retry, not as a 500 that leaves the board frozen. Django logs
    # the traceback either way.
    except Exception:
        return JsonResponse({"ok": False, "error": "Action refusée."}, status=400)
    match = Match.objects.get(pk=match_id)
    return JsonResponse({"ok": True, "match": state_for(match, request.user)})
