"""Conventions every game page owes the player.

Scanned as text rather than rendered: rendering nine games means nine live
matches with nine different shapes of state, and what is being checked here is
a markup convention that holds before any of that exists.
"""
from pathlib import Path

import pytest

GAMES = Path(__file__).resolve().parent.parent / "templates" / "games"
#: `room.html` is the lobby and `error.html` is not a game.
PAGES = sorted(p for p in GAMES.glob("*.html") if p.name not in {"error.html", "room.html"})


def test_there_are_pages_to_check():
    # Every assertion below is vacuous if the glob ever stops matching.
    assert len(PAGES) == 9, [p.name for p in PAGES]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_one_info_dot_and_one_dialog(page):
    """The rules are behind a dot so the board gets the screen — and behind
    exactly one, which is not automatic: the shared partial used to render a
    button of its own, so every page quietly carried two."""
    text = page.read_text()
    assert text.count("data-howto-open") == 1
    assert text.count('include "partials/howto.html"') == 1
    assert text.count('include "partials/howto_end.html"') == 1


def test_the_partial_renders_no_button_of_its_own():
    partial = GAMES.parent / "partials" / "howto.html"
    # Inside the {% comment %} block it is documentation, so look past it.
    markup = partial.read_text().split("{% endcomment %}", 1)[-1]
    assert "data-howto-open" not in markup
    assert "data-howto" in markup, "the dialog itself still has to be there"
