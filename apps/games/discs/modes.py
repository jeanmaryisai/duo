"""Modes change how many discs, how cluttered the board is, and how long you
have. The clock is a backstop, not the point — almost every game ends because
somebody got their last disc home."""
from apps.games.core.registry import GameMode, GameOption

MODES = (
    GameMode(
        slug="classique",
        label="Quatre disques",
        description="Quatre chacun, dix quilles et quatre biais près de l'ouverture.",
        config={"discs": 4, "layout": "classique", "seconds": 210},
    ),
    GameMode(
        slug="couloir",
        label="Les entonnoirs",
        description="Trois disques et des biais qui ramènent vers l'ouverture. Pour apprendre.",
        config={"discs": 3, "layout": "couloir", "seconds": 180},
    ),
    GameMode(
        slug="atelier",
        label="L'atelier",
        description="Poutres à contourner, ressorts qui relancent, sable qui freine. La table compliquée.",
        config={"discs": 4, "layout": "atelier", "seconds": 240},
    ),
    GameMode(
        slug="nu",
        label="Table nue",
        description="Aucun obstacle. Que des bandes et votre poignet.",
        config={"discs": 4, "layout": "nu", "seconds": 180},
    ),
    GameMode(
        slug="long",
        label="Six disques",
        description="Six chacun. Ça devient un embouteillage devant l'ouverture.",
        config={"discs": 6, "layout": "classique", "seconds": 300},
    ),
)

#: The one dial worth turning independently of the mode: how long the game is.
#: The layout stays a mode, because a layout is a different board rather than a
#: bigger one.
OPTIONS = (
    GameOption(key="discs", label="Disques chacun", minimum=2, maximum=8, default=4,
               help="2 pour une manche rapide, 8 pour un embouteillage"),
)
