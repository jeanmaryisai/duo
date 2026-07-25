from django.apps import AppConfig


class FreeThrowConfig(AppConfig):
    name = "apps.games.freethrow"
    label = "freethrow"
    verbose_name = "Jeu — Lancer franc"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
