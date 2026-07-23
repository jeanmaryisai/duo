from django.apps import AppConfig


class SkyDuelConfig(AppConfig):
    name = "apps.games.skyduel"
    label = "skyduel"
    verbose_name = "Jeu — Duel aérien"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
