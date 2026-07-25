"""Modes change the canvas, never the rules — and every one of their knobs is
also a dial the players can turn themselves at setup."""
from apps.games.core.registry import GameMode, GameOption

MODES = (
    GameMode(
        slug="classique",
        label="12 × 12, six couleurs",
        description="Un coup d'œil de 2 secondes, 40 pixels de peinture. Le format de référence.",
        config={"size": 12, "colors": 6, "budget": 40, "peek": 2, "peeks": 1},
    ),
    GameMode(
        slug="facile",
        label="8 × 8, trois couleurs",
        description="Petit tableau, 4 secondes pour regarder, 24 pixels. Pour une première fois.",
        config={"size": 8, "colors": 3, "budget": 24, "peek": 4, "peeks": 1},
    ),
    GameMode(
        slug="grand",
        label="16 × 16, six couleurs",
        description="Grand format, 3 secondes, 70 pixels. Il faut vraiment mémoriser.",
        config={"size": 16, "colors": 6, "budget": 70, "peek": 3, "peeks": 1},
    ),
    GameMode(
        slug="silhouette",
        label="12 × 12, une seule couleur",
        description="Noir ou rien, 2 secondes, 30 pixels. Que la forme compte.",
        config={"size": 12, "colors": 1, "budget": 30, "peek": 2, "peeks": 1},
    ),
    GameMode(
        slug="flash",
        label="Flash",
        description="Une seule seconde pour regarder, et deux coups d'œil en tout.",
        config={"size": 10, "colors": 4, "budget": 30, "peek": 1, "peeks": 2},
    ),
)

#: Everything about the canvas is a dial. "Personnalisable sur la résolution du
#: tableau, le nombre limite de pixels" — so these are the knobs, and the modes
#: above are just presets of them.
OPTIONS = (
    GameOption(key="size", label="Résolution", minimum=6, maximum=20, default=12,
               help="cases de côté"),
    GameOption(key="colors", label="Couleurs", minimum=1, maximum=6, default=6),
    GameOption(key="budget", label="Peinture", minimum=6, maximum=200, default=40,
               help="pixels maximum"),
    GameOption(key="peek", label="Coup d'œil", minimum=1, maximum=10, default=2,
               help="secondes"),
    GameOption(key="peeks", label="Coups d'œil", minimum=1, maximum=5, default=1,
               help="nombre"),
)
