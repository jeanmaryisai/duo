"""Modes pick a circuit and a lap count.

Ordered easiest to hardest, which is also widest to narrowest road: the tarmac
half-width lives in `track.TRACKS` and is the real difficulty dial. The lap
counts climb with it, so the technical circuits are also the long ones — a
sprint round a hairpin course is over before either of you has learnt it.
"""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="sprint",
        label="Sprint · 3 tours",
        description="Trois tours sur l'anneau, route large. Le temps d'une chanson.",
        config={"track": "anneau", "laps": 3},
    ),
    GameMode(
        slug="anneau",
        label="L'anneau · 6 tours",
        description="Un ovale franc et large. On apprend la voiture avant d'apprendre le tracé.",
        config={"track": "anneau", "laps": 6},
    ),
    GameMode(
        slug="arachide",
        label="L'arachide · 7 tours",
        description="Deux grandes courbes et un rétrécissement au milieu. Le doublage se joue là.",
        config={"track": "arachide", "laps": 7},
    ),
    GameMode(
        slug="trefle",
        label="Le trèfle · 7 tours",
        description="Trois lobes, six virages serrés, et deux flaques d'huile. Le frein sert vraiment.",
        config={"track": "trefle", "laps": 7},
    ),
    GameMode(
        slug="huit",
        label="Le huit · 8 tours",
        description="Le tracé se croise en son milieu : deux fois par tour, vous arrivez au même endroit par deux côtés.",
        config={"track": "huit", "laps": 8},
    ),
    GameMode(
        slug="epingle",
        label="Les épingles · 9 tours",
        description="Huit virages, la route la plus étroite, quatre flaques d'huile. Le tracé qui punit.",
        config={"track": "epingle", "laps": 9},
    ),
    GameMode(
        slug="montagne",
        label="La montagne · 14 tours",
        description="Dix virages et de quoi les sentir tous. La longue, celle où on finit par craquer.",
        config={"track": "montagne", "laps": 14},
    ),
)
