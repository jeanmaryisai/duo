from django.apps import AppConfig


class DefuseConfig(AppConfig):
    name = "apps.games.defuse"
    label = "defuse"
    verbose_name = "Jeu — Désamorçage"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
