"""Modes turn three knobs: how many balls, how much wind, and whether the
hoop walks backwards."""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="franc",
        label="Lancer franc",
        description="Cinq ballons chacun, même distance, aucun vent. Que de la régularité.",
        config={"shots": 5, "wind": 0, "walk_back": False},
    ),
    GameMode(
        slug="vent",
        label="Dans le vent",
        description="Même distance, mais une rafale différente à chaque ballon. Elle est affichée avant.",
        config={"shots": 5, "wind": 110, "walk_back": False},
    ),
    GameMode(
        slug="concours",
        label="Concours",
        description="Huit ballons : le panier recule tous les deux tirs, et il y a du vent.",
        config={"shots": 8, "wind": 70, "walk_back": True},
    ),
    GameMode(
        slug="dix",
        label="Série de dix",
        description="Dix ballons chacun, sans vent. La partie longue, celle où on craque.",
        config={"shots": 10, "wind": 0, "walk_back": False},
    ),
)
