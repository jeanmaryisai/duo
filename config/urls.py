"""URL map.

No `accounts/` and no `admin/`: duo has no authentication, so there is no
login, no signup and no admin session to protect. A room code is the only key.
"""
from django.urls import include, path

urlpatterns = [
    path("", include("apps.accounts.urls")),
    path("duo/", include("apps.couples.urls")),
    path("room/", include("apps.games.core.urls")),
]
