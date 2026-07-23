from .services import get_active_couple


def current_couple(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    couple = get_active_couple(request.user)
    return {
        "couple": couple,
        "partner": couple.partner_of(request.user) if couple else None,
    }
