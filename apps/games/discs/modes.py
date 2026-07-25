"""Modes change how many discs and how cluttered the board is."""
from apps.games.core.registry import GameMode

MODES = (
    GameMode(
        slug="classique",
        label="Quatre disques",
        description="Quatre disques chacun, dix quilles. Le premier à tout envoyer en face gagne.",
        config={"discs": 4, "layout": "classique"},
    ),
    GameMode(
        slug="couloir",
        label="Les entonnoirs",
        description="Trois disques et des quilles qui guident vers l'ouverture. Pour apprendre.",
        config={"discs": 3, "layout": "couloir"},
    ),
    GameMode(
        slug="nu",
        label="Table nue",
        description="Aucune quille. Que des bandes et votre poignet.",
        config={"discs": 4, "layout": "nu"},
    ),
    GameMode(
        slug="long",
        label="Six disques",
        description="Six chacun. Ça devient un embouteillage devant l'ouverture.",
        config={"discs": 6, "layout": "classique"},
    ),
)
