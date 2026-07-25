from django.apps import AppConfig


class DiscsConfig(AppConfig):
    name = "apps.games.discs"
    label = "discs"
    verbose_name = "Jeu — Disques"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
