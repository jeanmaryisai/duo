"""Modes turn three knobs: how long, how far the ring slides, and how fast.

`sway = 0` is a deliberate mode rather than an oversight — the still ring is the
metronome version, where the whole game is repeating one shot under time
pressure. Everything else moves, because a ring that stays put has exactly one
correct power and the rest of the two minutes is a typing test.
"""
from apps.games.core.registry import GameMode, GameOption

MODES = (
    GameMode(
        slug="deux",
        label="Deux minutes",
        description="Deux minutes, le panier glisse doucement. Le concours normal.",
        config={"seconds": 120, "sway": 0.85, "period": 7.0, "drift": 0.0},
    ),
    GameMode(
        slug="fixe",
        label="Panier fixe",
        description="Le panier ne bouge pas. Trouve le bon geste, puis répète-le sans craquer.",
        config={"seconds": 120, "sway": 0.0, "period": 0.0, "drift": 0.0},
    ),
    GameMode(
        slug="pendule",
        label="Le pendule",
        description="Le panier balaie large et vite. Il faut viser là où il sera.",
        config={"seconds": 120, "sway": 0.95, "period": 4.5, "drift": 0.0},
    ),
    GameMode(
        slug="eclair",
        label="Soixante secondes",
        description="Une minute. Pas le temps de réfléchir à un raté.",
        config={"seconds": 60, "sway": 0.85, "period": 5.5, "drift": 0.0},
    ),
    GameMode(
        slug="marathon",
        label="Quatre minutes",
        description="Le panier glisse et recule aussi. La longue, celle où le bras fatigue.",
        config={"seconds": 240, "sway": 0.9, "period": 6.0, "drift": 0.45},
    ),
)

#: The one dial worth turning on its own. How the ring moves is a different game
#: each time and stays a mode; how long you play is just how long you play.
OPTIONS = (
    GameOption(key="seconds", label="Secondes", minimum=45, maximum=300, default=120,
               help="45 pour un sprint, 300 pour un vrai concours"),
)
