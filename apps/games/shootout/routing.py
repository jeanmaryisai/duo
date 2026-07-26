from django.urls import re_path

from .consumers import ShootoutConsumer

websocket_urlpatterns = [
    re_path(r"^ws/shootout/(?P<match_id>\d+)/$", ShootoutConsumer.as_asgi()),
]
