"""Settings for the automated test suite.

Everything here exists to make the suite self-contained — no Redis, no
Postgres, no external services — so `pytest` runs the same on a laptop or in
CI:

* an in-process channel layer (``InMemoryChannelLayer``), and
* a *file*-based SQLite database.

The database must be a file, not ``:memory:``. The socket tests reach the ORM
through ``database_sync_to_async``, which runs on a threadpool with its own
connection, and every connection to an in-memory SQLite gets its *own* empty
database. A shared file is what lets a row committed by a consumer be seen by
the test — and by the consumer running in the other thread.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from .base import *  # noqa: F401,F403

DEBUG = False

_TEST_DB = str(Path(tempfile.gettempdir()) / "duo_test.sqlite3")
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": _TEST_DB,
        # A generous busy-timeout absorbs the brief lock contention two
        # threadpool connections can create writing to one SQLite file.
        "OPTIONS": {"timeout": 20},
        "TEST": {"NAME": _TEST_DB},
    }
}

# The whole point: the tests never touch Redis.
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
# No manifest/compression during tests — nothing runs collectstatic here.
STORAGES["staticfiles"]["BACKEND"] = "django.contrib.staticfiles.storage.StaticFilesStorage"  # noqa: F405
# Fast, throwaway hashing keeps user-creation cheap across the suite.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# No standing start under test. Three real seconds on the front of every socket
# test buys nothing; `tests/test_countdown.py` sets it back and checks the
# frames go out.
SIM_COUNTDOWN = 0
