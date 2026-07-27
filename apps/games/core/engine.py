"""Engine contract.

An engine is pure logic over a Match: it reads `match.state`, validates an
action, mutates the state and returns the events worth persisting and
broadcasting. It never touches the ORM beyond the match it is handed, never
talks to the channel layer, and never renders anything — which is what makes
it testable without a database or a socket.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


class ActionError(Exception):
    """Invalid action. The message is shown to the player as-is."""


@dataclass
class Event:
    kind: str
    payload: dict[str, Any] = field(default_factory=dict)
    #: None means "both partners see it". A user id means a private event.
    audience: int | None = None


@dataclass
class Outcome:
    events: list[Event] = field(default_factory=list)
    finished: bool = False


def action(name: str) -> Callable:
    """Marks a method as a handler for a client action."""

    def decorator(func: Callable) -> Callable:
        func._action_name = name
        return func

    return decorator


class EngineMeta(type):
    def __new__(mcls, name, bases, namespace, **kwargs):
        cls = super().__new__(mcls, name, bases, namespace, **kwargs)
        handlers: dict[str, Callable] = {}
        for base in reversed(cls.__mro__):
            for attr in vars(base).values():
                action_name = getattr(attr, "_action_name", None)
                if action_name:
                    handlers[action_name] = attr
        cls.handlers = handlers
        return cls


class BaseEngine(metaclass=EngineMeta):
    slug: str = ""

    # --- lifecycle --------------------------------------------------------
    def default_config(self, mode) -> dict:
        return dict(mode.config)

    def initial_state(self, match) -> dict:
        raise NotImplementedError

    def public_state(self, match, viewer) -> dict:
        """State as `viewer` is allowed to see it. Secrets are redacted here
        and nowhere else — every transport goes through this method."""
        raise NotImplementedError

    def results(self, match) -> list[dict]:
        """[{"user_id": int, "score": int, "outcome": "win"|"loss"|"draw"}]"""
        return []

    # --- dispatch ---------------------------------------------------------
    def dispatch(self, match, actor, name: str, payload: dict) -> Outcome:
        handler = self.handlers.get(name)
        if handler is None:
            raise ActionError(f"Action inconnue : {name}")
        return handler(self, match, actor, payload or {})

    # --- helpers ----------------------------------------------------------
    @staticmethod
    def opponent_id(match, user) -> int:
        other = match.couple.partner_of(user)
        if other is None:
            raise ActionError("Ton duo n'est pas encore complet.")
        return other.pk

    @staticmethod
    def require_turn(match, user) -> None:
        turn = match.state.get("turn")
        if turn is not None and turn != user.pk:
            raise ActionError("Ce n'est pas ton tour.")

    @staticmethod
    def swap_turn(match, user) -> None:
        match.state["turn"] = BaseEngine.opponent_id(match, user)
