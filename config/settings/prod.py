from .base import *  # noqa: F401,F403

DEBUG = False

# base.py's SECRET_KEY/DATABASES both have silent dev fallbacks (an insecure
# default key, and SQLite — which also silently no-ops select_for_update,
# reopening the concurrency race apply_action's row lock exists to close).
# Prod must never inherit either fallback: no `default=`, so django-environ
# raises ImproperlyConfigured at startup if the env var is missing, instead
# of booting quietly into an insecure or unlocked configuration.
SECRET_KEY = env("SECRET_KEY")
DATABASES["default"] = env.db("DATABASE_URL")

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
