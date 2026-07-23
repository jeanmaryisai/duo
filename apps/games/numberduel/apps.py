from django.apps import AppConfig


class NumberDuelConfig(AppConfig):
    name = "apps.games.numberduel"
    label = "numberduel"
    verbose_name = "Jeu — Nombre juste"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
