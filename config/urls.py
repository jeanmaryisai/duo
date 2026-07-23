from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("", include("apps.accounts.urls")),
    path("couple/", include("apps.couples.urls")),
    path("room/", include("apps.games.core.urls")),
    path("leaderboard/", include("apps.leaderboard.urls")),
]
