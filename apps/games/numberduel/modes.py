"""Modes are data, not branches.

Each mode only changes three knobs: what kind of verdict a guess may carry,
how much of the history stays on screen, and whether attempts are capped.
Adding a mode is adding an entry here — the engine never grows an `if`.
"""
from apps.games.core.registry import GameMode

HINT_DIRECTION = "direction"  # plus haut / plus bas
HINT_BINARY = "binary"  # oui / non

HISTORY_FULL = "full"  # guesses and verdicts
HISTORY_VALUES = "values"  # guesses only, verdicts hidden
HISTORY_HIDDEN = "hidden"  # nothing but the attempt count

MODES = (
    GameMode(
        slug="guide",
        label="Guidé",
        description="Ton duo te dit plus haut ou plus bas, tu l'inscris. Tout l'historique reste affiché.",
        config={"hints": HINT_DIRECTION, "history": HISTORY_FULL, "min": 1, "max": 100, "max_attempts": None},
    ),
    GameMode(
        slug="aveugle",
        label="Aveugle",
        description="Seulement oui ou non. Tes essais restent listés, mais sans indice de direction.",
        config={"hints": HINT_BINARY, "history": HISTORY_VALUES, "min": 1, "max": 100, "max_attempts": None},
    ),
    GameMode(
        slug="memoire",
        label="Mémoire",
        description="Oui ou non, et rien à l'écran. À toi de retenir ce que tu as déjà essayé.",
        config={"hints": HINT_BINARY, "history": HISTORY_HIDDEN, "min": 1, "max": 100, "max_attempts": None},
    ),
    GameMode(
        slug="sprint",
        label="Sprint",
        description="Comme le mode guidé, mais sept essais chacun. Pas un de plus.",
        config={"hints": HINT_DIRECTION, "history": HISTORY_FULL, "min": 1, "max": 100, "max_attempts": 7},
    ),
)
