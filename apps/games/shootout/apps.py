from django.apps import AppConfig


class ShootoutConfig(AppConfig):
    name = "apps.games.shootout"
    label = "shootout"
    verbose_name = "Jeu — Concours de tirs"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
