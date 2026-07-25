"""Modes pick a circuit and a lap count."""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="anneau",
        label="L'anneau · 5 tours",
        description="Un ovale franc. On apprend la voiture avant d'apprendre le tracé.",
        config={"track": "anneau", "laps": 5},
    ),
    GameMode(
        slug="arachide",
        label="L'arachide · 5 tours",
        description="Deux grandes courbes et un rétrécissement au milieu. Le doublage se joue là.",
        config={"track": "arachide", "laps": 5},
    ),
    GameMode(
        slug="trefle",
        label="Le trèfle · 4 tours",
        description="Trois lobes, donc six virages serrés. Le frein sert vraiment.",
        config={"track": "trefle", "laps": 4},
    ),
    GameMode(
        slug="sprint",
        label="Sprint · 2 tours",
        description="Deux tours sur l'anneau. Le temps d'une chanson.",
        config={"track": "anneau", "laps": 2},
    ),
)
