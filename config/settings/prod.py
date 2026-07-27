from .base import *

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
# …except the health probe. It runs *inside* the network, over plain HTTP, and
# without this exemption every check reads 301 instead of the answer — which a
# host reads as "unhealthy" forever.
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# Only makes the domain *eligible* for the browser preload list; it submits
# nothing. The commitment that actually matters was made on the line above —
# with `INCLUDE_SUBDOMAINS`, no subdomain of this domain can serve plain HTTP
# for a year, preload or not.
SECURE_HSTS_PRELOAD = True
# TLS is terminated by the reverse proxy, so the request Django sees arrives on
# plain HTTP. Without this, `request.is_secure()` is False: SECURE_SSL_REDIRECT
# then redirects every request to https, the proxy forwards it back as http, and
# the browser gives up on a redirect loop.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Django checks a POST's `Origin` header against the host it thinks it is
# serving, *with the scheme attached*. Behind a proxy that is exactly where a
# deployment breaks in a way nobody guesses from the error: every form on the
# site answers 403, including the one that creates your duo.
#
# Derived from ALLOWED_HOSTS so there is one list to keep right rather than two
# that can disagree. A wildcard host (`.duo.example.com`, which Django reads as
# "and every subdomain") becomes the origin wildcard Django wants for the same
# thing. Override with CSRF_TRUSTED_ORIGINS if you ever need a bare-http origin.
def _origin(host: str) -> str:
    return f"https://*{host}" if host.startswith(".") else f"https://{host}"


CSRF_TRUSTED_ORIGINS = env.list(
    "CSRF_TRUSTED_ORIGINS",
    default=[_origin(h) for h in ALLOWED_HOSTS if h != "*"],
)
