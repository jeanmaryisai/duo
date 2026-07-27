"""Game registry.

A game is a Django app that, in its AppConfig.ready(), registers one GameSpec.
Nothing in core imports a concrete game, and adding a fourth game never means
editing core — that is the whole point of this indirection.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only
    from .engine import BaseEngine


@dataclass(frozen=True)
class GameMode:
    slug: str
    label: str
    description: str
    config: dict = field(default_factory=dict)


@dataclass(frozen=True)
class GameOption:
    """A knob the players may turn when they start a match.

    A mode is a preset; an option is a dial on top of it. The word game is why
    this exists — "choose whatever word length you like" is a number, not four
    more modes — and the drawing game uses it for board size and paint budget.

    `key` is the `Match.config` key it writes. The setup form only accepts keys
    a game has actually declared, so this list *is* the whitelist.
    """

    key: str
    label: str
    minimum: int
    maximum: int
    default: int
    help: str = ""


@dataclass(frozen=True)
class GameSpec:
    slug: str
    name: str
    tagline: str
    engine: type[BaseEngine]
    template: str
    modes: tuple[GameMode, ...] = ()
    options: tuple[GameOption, ...] = ()
    #: Realtime games run their own consumer and tick loop instead of the
    #: turn-based request/action cycle.
    realtime: bool = False
    order: int = 100

    def option(self, key: str) -> GameOption | None:
        return next((o for o in self.options if o.key == key), None)

    def mode(self, slug: str) -> GameMode:
        for mode in self.modes:
            if mode.slug == slug:
                return mode
        raise KeyError(f"Unknown mode {slug!r} for game {self.slug!r}")

    @property
    def default_mode(self) -> str:
        return self.modes[0].slug if self.modes else "default"


class GameRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, GameSpec] = {}

    def register(self, spec: GameSpec) -> None:
        if spec.slug in self._specs:
            raise ValueError(f"Game {spec.slug!r} is already registered.")
        self._specs[spec.slug] = spec

    def get(self, slug: str) -> GameSpec:
        try:
            return self._specs[slug]
        except KeyError as exc:
            raise KeyError(f"No game registered under {slug!r}.") from exc

    def all(self) -> list[GameSpec]:
        return sorted(self._specs.values(), key=lambda s: (s.order, s.name))

    def choices(self) -> Iterable[tuple[str, str]]:
        return [(spec.slug, spec.name) for spec in self.all()]


registry = GameRegistry()
