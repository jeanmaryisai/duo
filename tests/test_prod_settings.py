"""The production settings module, checked without deploying anything.

Every failure guarded here is one that only appears on a live server, and two of
them appear as something other than what they are: a missing proxy-aware CSRF
origin looks like "all my forms are broken", and a `DEBUG=True` that leaked
through looks like nothing at all until a traceback shows a stranger the secret
key. The module is cheap to import; there is no reason to find these out from a
VPS instead.
"""
from __future__ import annotations

import importlib
import os
from unittest import mock

import environ
import pytest
from django.core.exceptions import ImproperlyConfigured

REAL = {
    "SECRET_KEY": "x" * 60,
    "DATABASE_URL": "postgres://duo:duo@db:5432/duo",
    "ALLOWED_HOSTS": "duo.example.com",
}


def load_prod(**overrides):
    """Import the settings fresh under a given environment.

    Two details, both learned by getting them wrong:

    * **`base` is reloaded too.** `prod` does `from .base import *`, and on a
      reload that only rebinds names from the copy already in `sys.modules` —
      so ALLOWED_HOSTS would keep whatever it had when the suite started and
      every assertion here would be about the test settings.
    * **`read_env` is stubbed out.** `base` reads the developer's own `.env`
      from disk. A test that let it would pass or fail depending on what is in
      one untracked file on one machine.
    """
    env = {**REAL, **overrides}
    env = {k: v for k, v in env.items() if v is not None}
    with mock.patch.dict(os.environ, env, clear=True), \
            mock.patch.object(environ.Env, "read_env"):
        importlib.reload(importlib.import_module("config.settings.base"))
        return importlib.reload(importlib.import_module("config.settings.prod"))


@pytest.fixture(autouse=True)
def _restore_settings_modules():
    """Put `sys.modules` back the way it was found. Nothing else reads these
    modules directly — Django copied its settings long ago — but leaving a
    module holding a stranger's ALLOWED_HOSTS is the kind of thing that makes
    the *next* failure confusing."""
    yield
    with mock.patch.object(environ.Env, "read_env"):
        importlib.reload(importlib.import_module("config.settings.base"))


# --- it must refuse to start rather than start wrong ------------------------
@pytest.mark.parametrize("missing", ["SECRET_KEY", "DATABASE_URL"])
def test_prod_refuses_to_boot_without_the_things_it_cannot_guess(missing):
    """`base.py` has a dev fallback for both — an insecure literal key, and
    SQLite, which silently no-ops `select_for_update` and reopens the very race
    `apply_action`'s row lock exists to close. Inheriting either in production is
    worse than not booting."""
    with pytest.raises(ImproperlyConfigured):
        load_prod(**{missing: None})


def test_debug_is_off_even_if_the_environment_asks_for_it():
    """A stray DEBUG=True in a hosting panel would serve tracebacks — with the
    secret key in them — to anyone who could reach a 500."""
    assert load_prod(DEBUG="True").DEBUG is False


# --- the one that breaks every form ----------------------------------------
def test_csrf_origins_follow_allowed_hosts():
    """Django compares a POST's `Origin` against the host *with the scheme*.
    Behind a proxy, getting this wrong answers 403 to every form on the site,
    including the one that creates your duo — so it is derived rather than being
    a second list that can disagree with the first."""
    prod = load_prod(ALLOWED_HOSTS="duo.example.com,jeu.example.org")
    assert prod.CSRF_TRUSTED_ORIGINS == [
        "https://duo.example.com",
        "https://jeu.example.org",
    ]


def test_a_wildcard_host_becomes_a_wildcard_origin():
    """Django reads a leading dot in ALLOWED_HOSTS as "and every subdomain"; the
    CSRF list spells the same thing `https://*.host`. A straight copy would
    produce `https://.host`, which matches nothing."""
    assert load_prod(ALLOWED_HOSTS=".duo.example.com").CSRF_TRUSTED_ORIGINS == [
        "https://*.duo.example.com",
    ]


def test_an_explicit_list_still_wins():
    prod = load_prod(CSRF_TRUSTED_ORIGINS="https://elsewhere.test")
    assert prod.CSRF_TRUSTED_ORIGINS == ["https://elsewhere.test"]


# --- behind a reverse proxy -------------------------------------------------
def test_it_knows_tls_is_terminated_upstream():
    """Without this, `request.is_secure()` is False, SECURE_SSL_REDIRECT sends
    every request to https, the proxy forwards it back as http, and the browser
    gives up on a redirect loop. The app is simply unreachable."""
    prod = load_prod()
    assert prod.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert prod.SECURE_SSL_REDIRECT is True
    assert prod.SESSION_COOKIE_SECURE and prod.CSRF_COOKIE_SECURE


def test_the_health_probe_is_exempt_from_the_https_redirect():
    """It runs inside the network over plain http. Without the exemption every
    check reads 301 instead of the answer, and the host calls a perfectly
    healthy container dead — forever, since a 301 never becomes a 200."""
    assert r"^healthz$" in load_prod().SECURE_REDIRECT_EXEMPT


# --- the session *is* the identity -----------------------------------------
def test_a_session_outlives_a_fortnight():
    """There is no account to log back into: when the cookie expires the player
    is gone, and with them their name, their mascot and their half of the
    couple. Django's two-week default is a data-loss bug in this app."""
    prod = load_prod()
    assert prod.SESSION_COOKIE_AGE >= 60 * 60 * 24 * 180
    assert prod.SESSION_SAVE_EVERY_REQUEST is True, "…and it has to roll, not just be long"
