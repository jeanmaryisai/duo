from django.apps import AppConfig


class MirrorConfig(AppConfig):
    name = "apps.games.mirror"
    label = "mirror"
    verbose_name = "Jeu — Miroir"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
