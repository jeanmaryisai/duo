from django.urls import re_path

from .consumers import DiscsConsumer

websocket_urlpatterns = [
    re_path(r"^ws/table/(?P<match_id>\d+)/$", DiscsConsumer.as_asgi()),
]
