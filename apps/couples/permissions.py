"""Single source of truth for couple access checks."""
from django.core.exceptions import PermissionDenied

from .models import Couple


def require_membership(user, couple: Couple) -> None:
    if not couple.has(user):
        raise PermissionDenied("Tu n'es pas dans ce duo.")
