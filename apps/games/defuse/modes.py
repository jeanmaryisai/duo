"""Modes turn two knobs: how many modules, and how long the fuse is."""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="classique",
        label="Trois modules · 4 min",
        description="Les fils, le clavier, l'afficheur. Vous changez de rôle à chaque module.",
        config={"modules": 3, "seconds": 240},
    ),
    GameMode(
        slug="initiation",
        label="Deux modules · 5 min",
        description="Pour la première fois. Large sur le temps, court sur la bombe.",
        config={"modules": 2, "seconds": 300},
    ),
    GameMode(
        slug="serre",
        label="Trois modules · 2 min 30",
        description="Le même travail, moitié moins de temps. C'est là qu'on crie.",
        config={"modules": 3, "seconds": 150},
    ),
    GameMode(
        slug="marathon",
        label="Six modules · 8 min",
        description="Deux tours complets des trois modules. Prévoyez de l'eau.",
        config={"modules": 6, "seconds": 480},
    ),
)
