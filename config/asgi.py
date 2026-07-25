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

from apps.accounts.middleware import PlayerAuthMiddlewareStack  # noqa: E402
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402

from config.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(
            PlayerAuthMiddlewareStack(URLRouter(websocket_urlpatterns))
        ),
    }
)
