"""Shared test configuration.

Django/settings wiring is handled by pytest-django via `pytest.ini`
(`DJANGO_SETTINGS_MODULE = config.settings.test`), so nothing here needs to
call `django.setup()`. What lives here are two autouse fixtures that keep the
realtime tests isolated from each other.
"""
from __future__ import annotations

import asyncio
import os
from contextlib import suppress

import pytest

# Belt-and-suspenders for any tool that imports this file without pytest-django
# having configured settings yet.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.test")


@pytest.fixture(autouse=True)
def in_memory_channel_layer(settings):
    """Force a fresh in-process channel layer for every test.

    Re-assigning `CHANNEL_LAYERS` fires Django's `setting_changed` signal,
    which Channels listens for and uses to drop its cached backend — so each
    test gets a brand-new `InMemoryChannelLayer` and no group membership or
    queued message leaks from one test into the next. No Redis, ever.
    """
    settings.CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"},
    }
    return settings.CHANNEL_LAYERS


@pytest.fixture(autouse=True)
async def isolate_sim_sessions():
    """Every realtime game keeps its live sessions in a process-global manager.
    Clear all of them around every test so a session from one test can never be
    reused by another (SQLite may hand back the same match primary key).

    `MANAGERS` is walked rather than naming skyduel and racer one at a time, so
    a future realtime game is isolated without touching this file.

    This fixture is async on purpose: its teardown then runs *inside* the
    test's still-open event loop, so a running task can be cancelled **and
    awaited**. A sync fixture tears down after pytest-asyncio has closed the
    loop, where `cancel()` raises "Event loop is closed" and the abandoned task
    later prints "Task was destroyed but it is pending!" at shutdown.
    """
    # Imported here, not at module scope: Django apps must be loaded first.
    from apps.games.core.realtime import MANAGERS

    for manager in MANAGERS:
        manager._sessions.clear()
    yield
    for manager in MANAGERS:
        for session in list(manager._sessions.values()):
            task = session.task
            if task is None or task.done():
                continue
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task  # let the cancellation actually land before moving on
        manager._sessions.clear()
