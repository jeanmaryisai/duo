"""Socket message handlers.

The consumer owns the connection; handlers own the meaning of a message.
Each module registers coroutines under a message type, so the consumer's
receive method never becomes a switchboard of if/elif.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

Handler = Callable[..., Awaitable[None]]
_handlers: dict[str, Handler] = {}


def register(kind: str) -> Callable[[Handler], Handler]:
    def decorator(func: Handler) -> Handler:
        if kind in _handlers:
            raise ValueError(f"Handler for {kind!r} already registered.")
        _handlers[kind] = func
        return func

    return decorator


def get(kind: str) -> Handler | None:
    return _handlers.get(kind)


def load_handlers() -> None:
    from . import blast, chat, mascot, match, presence  # noqa: F401
