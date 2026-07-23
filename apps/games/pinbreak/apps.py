from django.apps import AppConfig


class PinBreakConfig(AppConfig):
    name = "apps.games.pinbreak"
    label = "pinbreak"
    verbose_name = "Jeu — Code secret"

    def ready(self) -> None:
        from apps.games.core.registry import registry

        from .engine import SPEC

        registry.register(SPEC)
