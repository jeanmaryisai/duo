from django.urls import path

from . import views

app_name = "games"

urlpatterns = [
    path("", views.room, name="room"),
    path("start/<slug:slug>/", views.start, name="start"),
    path("m/<int:match_id>/", views.match_detail, name="match"),
    path("m/<int:match_id>/act/", views.act, name="act"),
    path("m/<int:match_id>/leave/", views.leave, name="leave"),
    path("m/<int:match_id>/again/", views.again, name="again"),
]
