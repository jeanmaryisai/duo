"""ASGI entrypoint.

HTTP goes through Django as usual; websockets go through the realtime router.
There is no authentication: the socket reads the same session cookie the
page did and attaches that session's player, so a consumer can trust
`scope["user"]` without a handshake of its own.
"""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
django_asgi_app = get_asgi_application()

# Everything below imports *after* the line above on purpose, and moving any of
# it to the top breaks the app: `get_asgi_application()` is what populates the
# app registry, and these modules touch models the moment they are imported.
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator

from apps.accounts.middleware import PlayerAuthMiddlewareStack
from config.routing import websocket_urlpatterns

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(
            PlayerAuthMiddlewareStack(URLRouter(websocket_urlpatterns))
        ),
    }
)
