"""Modes turn three knobs: how many balls, how many wind tunnels, and whether
the hoop walks backwards."""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="franc",
        label="Lancer franc",
        description="Cinq ballons chacun, même distance, air calme. Que de la régularité.",
        config={"shots": 5, "tunnels": 0, "walk_back": False},
    ),
    GameMode(
        slug="souffle",
        label="Le souffle",
        description="Un couloir d'air en travers du terrain. Tu le vois : passe au-dessus, ou sers-t'en.",
        config={"shots": 5, "tunnels": 1, "walk_back": False},
    ),
    GameMode(
        slug="tempete",
        label="Tempête",
        description="Deux couloirs d'air, à des hauteurs différentes. Il faut vraiment viser entre.",
        config={"shots": 6, "tunnels": 2, "walk_back": False},
    ),
    GameMode(
        slug="concours",
        label="Concours",
        description="Huit ballons : le panier recule tous les deux tirs, et l'air s'en mêle.",
        config={"shots": 8, "tunnels": 1, "walk_back": True},
    ),
    GameMode(
        slug="placement",
        label="Tu poses, il tire",
        description="C'est ton duo qui décide d'où tu tires, et toi d'où il tire. Six ballons chacun.",
        config={"shots": 6, "tunnels": 1, "walk_back": False, "placed": True},
    ),
    GameMode(
        slug="dix",
        label="Série de dix",
        description="Dix ballons chacun, air calme. La partie longue, celle où on craque.",
        config={"shots": 10, "tunnels": 0, "walk_back": False},
    ),
)
