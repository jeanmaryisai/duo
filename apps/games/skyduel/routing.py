from django.urls import path

from .consumers import ArenaConsumer

websocket_urlpatterns = [path("ws/arena/<int:match_id>/", ArenaConsumer.as_asgi())]
