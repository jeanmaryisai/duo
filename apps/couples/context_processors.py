from .services import get_active_couple


def current_couple(request):
    """`couple` is the room you are in, or None. Every visitor is a player, so
    there is no anonymous case to guard against any more."""
    player = getattr(request, "user", None)
    if player is None:
        return {}
    couple = get_active_couple(player)
    return {
        "couple": couple,
        "partner": couple.partner_of(player) if couple else None,
    }
