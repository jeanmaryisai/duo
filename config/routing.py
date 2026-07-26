"""Aggregates websocket routes declared by each app."""
from apps.games.discs.routing import websocket_urlpatterns as discs_ws
from apps.games.racer.routing import websocket_urlpatterns as racer_ws
from apps.games.shootout.routing import websocket_urlpatterns as shootout_ws
from apps.games.skyduel.routing import websocket_urlpatterns as skyduel_ws
from apps.realtime.routing import websocket_urlpatterns as realtime_ws

websocket_urlpatterns = [*realtime_ws, *skyduel_ws, *racer_ws, *shootout_ws, *discs_ws]
