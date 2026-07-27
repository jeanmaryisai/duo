"""Settings shared by every environment.

Environment-specific modules (dev / prod) import * from here and override.
Nothing in this file may read a value that only exists in one environment.
"""
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
)
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="dev-only-insecure-key")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")

# --- Applications ---------------------------------------------------------
# No admin and no sites: there is nothing to log into, so an admin would be
# either unreachable or an unauthenticated hole. `contrib.auth` stays only
# because AUTH_USER_MODEL and every FK to it live there.
DJANGO_APPS = [
    "daphne",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "channels",
]

LOCAL_APPS = [
    "apps.accounts",
    "apps.couples",
    "apps.realtime",
    "apps.games.core",
    # Each game is a self-contained app. Adding a game = adding a line here.
    "apps.games.numberduel",
    "apps.games.pinbreak",
    "apps.games.skyduel",
    "apps.games.mirror",
    "apps.games.defuse",
    "apps.games.freethrow",
    "apps.games.shootout",
    "apps.games.discs",
    "apps.games.racer",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    # Replaces AuthenticationMiddleware: a visitor becomes a player instead of
    # logging in. See apps/accounts/middleware.py.
    "apps.accounts.middleware.PlayerMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
# ASGI only. There is no WSGI entry point: half this app is websockets, and a
# WSGI server would serve the other half while silently dropping them.
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.couples.context_processors.current_couple",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR}/db.sqlite3")}

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [env("REDIS_URL", default="redis://127.0.0.1:6379/0")]},
    }
}

AUTH_USER_MODEL = "accounts.User"
# No passwords exist, so there is nothing to validate and nothing to
# authenticate against. Identity is a session row (apps/accounts/middleware.py)
# and access control is room membership.
AUTHENTICATION_BACKENDS: list[str] = []

# **The session is the identity.** There is no account to log back into: when
# the cookie expires the player is gone, and with them their name, their mascot
# and their half of the couple. Django's two-week default would quietly delete
# your duo every fortnight — which is a data-loss bug, not a session policy.
#
# A year, rolled on every request, so it only ever runs out on a browser nobody
# has opened in twelve months. The extra write per request is one row for two
# people; the alternative is re-pairing with a new code.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 365
SESSION_SAVE_EVERY_REQUEST = True

LANGUAGE_CODE = "fr-ca"
TIME_ZONE = "America/Toronto"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
