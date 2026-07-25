from django.urls import re_path

from .consumers import RaceConsumer

websocket_urlpatterns = [
    re_path(r"^ws/race/(?P<match_id>\d+)/$", RaceConsumer.as_asgi()),
]
