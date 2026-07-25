"""Modes change the canvas, never the rules."""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="classique",
        label="12 × 12, six couleurs",
        description="Assez grand pour faire un vrai dessin, assez petit pour le décrire.",
        config={"size": 12, "colors": 6},
    ),
    GameMode(
        slug="facile",
        label="8 × 8, trois couleurs",
        description="Une première partie. Ça se décrit case par case.",
        config={"size": 8, "colors": 3},
    ),
    GameMode(
        slug="grand",
        label="16 × 16, six couleurs",
        description="Grand format. Prévoyez du temps et de la patience.",
        config={"size": 16, "colors": 6},
    ),
    GameMode(
        slug="silhouette",
        label="12 × 12, une seule couleur",
        description="Noir ou rien. Que la forme compte — c'est le mode le plus dur à décrire.",
        config={"size": 12, "colors": 1},
    ),
)
