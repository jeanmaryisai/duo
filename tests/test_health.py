"""`/healthz`.

A health probe is only worth having if it fails when the app is unusable, and a
container that is *listening* is not the same as one that can serve a game: with
Postgres gone every page is a 500, and with Redis gone every live game hangs on
"En attente de ton duo" forever while the process looks perfectly fine.
"""
from __future__ import annotations

import json
from unittest import mock

import pytest
from django.urls import reverse

from apps.accounts.middleware import SESSION_KEY
from apps.accounts.models import User

pytestmark = pytest.mark.django_db


def test_healthy_is_a_plain_200(client):
    response = client.get(reverse("healthz"))
    assert response.status_code == 200
    assert json.loads(response.content) == {"ok": True}


def test_a_broken_database_answers_503_and_names_it(client):
    with mock.patch("config.health._database", side_effect=OSError("no route to host")):
        response = client.get(reverse("healthz"))
    assert response.status_code == 503
    body = json.loads(response.content)
    assert body["ok"] is False
    assert "no route to host" in body["failing"]["database"]


def test_a_broken_channel_layer_answers_503_and_names_it(client):
    """The failure that is otherwise invisible: HTTP keeps working, and only the
    four live games are dead."""
    with mock.patch("config.health._channel_layer", return_value="unreachable"):
        response = client.get(reverse("healthz"))
    assert response.status_code == 503
    assert json.loads(response.content)["failing"] == {"channels": "unreachable"}


def test_one_failure_does_not_hide_the_other(client):
    with mock.patch("config.health._database", return_value="db down"), \
            mock.patch("config.health._channel_layer", return_value="redis down"):
        body = json.loads(client.get(reverse("healthz")).content)
    assert set(body["failing"]) == {"database", "channels"}


def test_probing_does_not_mint_a_player(client):
    """Every request to this app creates a player on first contact — that is the
    whole identity system. A monitor polling every twenty seconds would add four
    thousand rows a day, each of them a person who does not exist."""
    before = User.objects.count()
    for _ in range(5):
        assert client.get(reverse("healthz")).status_code == 200
    assert User.objects.count() == before
    assert SESSION_KEY not in client.session


def test_the_probe_is_cheap_enough_to_run_every_twenty_seconds(client):
    """Two round trips, not a page render: it must not walk the match table or
    build a room. If this ever needs a query count, it has grown into a view."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as queries:
        client.get(reverse("healthz"))
    assert len(queries) <= 2, [q["sql"] for q in queries]


# --- the error pages --------------------------------------------------------
def test_the_404_page_renders(client, settings):
    """A broken error template is invisible until the moment you need it, and
    then it replaces a bad link with Django's bare built-in page."""
    settings.DEBUG = False
    settings.ALLOWED_HOSTS = ["testserver"]
    response = client.get("/nope-does-not-exist")
    assert response.status_code == 404
    assert "Retour au salon" in response.content.decode()


def test_the_500_page_renders_without_touching_anything(client):
    """It must not extend base.html: a 500 often *is* the database being gone,
    and base.html's context processor looks up the current couple. Rendering the
    error page would then raise inside the error handler and Django would fall
    all the way back to its bare built-in text."""
    from django.template.loader import render_to_string

    html = render_to_string("500.html")
    assert "Quelque chose a cassé" in html
    assert "{%" not in html and "{{" not in html, "no unrendered tags"
