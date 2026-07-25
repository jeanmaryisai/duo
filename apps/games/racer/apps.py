from django.apps import AppConfig


class RacerConfig(AppConfig):
    name = "apps.games.racer"
    label = "racer"
    verbose_name = "Jeu — Course"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
