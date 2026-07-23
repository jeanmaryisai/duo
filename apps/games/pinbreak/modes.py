from apps.games.core.registry import GameMode

HISTORY_FULL = "full"
HISTORY_HIDDEN = "hidden"

MODES = (
    GameMode(
        slug="classique",
        label="Classique",
        description="Quatre chiffres, répétitions permises, tout le tableau d'essais reste visible.",
        config={"length": 4, "repeats": True, "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="strict",
        label="Strict",
        description="Quatre chiffres tous différents. La déduction va plus vite, les erreurs coûtent plus cher.",
        config={"length": 4, "repeats": False, "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="long",
        label="Cinq chiffres",
        description="Un chiffre de plus. Sortez un papier, ou pas.",
        config={"length": 5, "repeats": True, "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="memoire",
        label="Mémoire",
        description="Aucun tableau à l'écran. Vos essais, vous les retenez.",
        config={"length": 4, "repeats": True, "history": HISTORY_HIDDEN, "max_attempts": None},
    ),
)
