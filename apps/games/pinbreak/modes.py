"""Modes are data, not branches.

A mode turns four knobs and nothing else: the alphabet the secret is drawn
from, its length, whether repeats are allowed, and how much of the board stays
on screen. "Quatre chiffres" and "un mot de cinq lettres" are the same engine
with a different alphabet.
"""
from apps.games.core.registry import GameMode, GameOption

HISTORY_FULL = "full"
HISTORY_HIDDEN = "hidden"

ALPHABET_DIGITS = "digits"
ALPHABET_LETTERS = "letters"

MODES = (
    GameMode(
        slug="classique",
        label="Chiffres — classique",
        description="Quatre chiffres, répétitions permises, tout le tableau d'essais reste visible.",
        config={"alphabet": ALPHABET_DIGITS, "length": 4, "repeats": True,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="strict",
        label="Chiffres — strict",
        description="Quatre chiffres tous différents. La déduction va plus vite, les erreurs coûtent plus cher.",
        config={"alphabet": ALPHABET_DIGITS, "length": 4, "repeats": False,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="long",
        label="Chiffres — cinq",
        description="Un chiffre de plus. Sortez un papier, ou pas.",
        config={"alphabet": ALPHABET_DIGITS, "length": 5, "repeats": True,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="memoire",
        label="Chiffres — mémoire",
        description="Aucun tableau à l'écran. Vos essais, vous les retenez.",
        config={"alphabet": ALPHABET_DIGITS, "length": 4, "repeats": True,
                "history": HISTORY_HIDDEN, "max_attempts": None},
    ),
    GameMode(
        slug="mot",
        label="Mots",
        description="Le même jeu avec des mots. Choisis la longueur ci-dessous — accents ignorés.",
        config={"alphabet": ALPHABET_LETTERS, "length": 5, "repeats": True,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="mot-memoire",
        label="Mots — mémoire",
        description="Des mots, et aucun tableau à l'écran. Vos essais, vous les retenez.",
        config={"alphabet": ALPHABET_LETTERS, "length": 5, "repeats": True,
                "history": HISTORY_HIDDEN, "max_attempts": None},
    ),
)

#: One dial on top of the presets. Word length is a number people want to
#: choose, not four more modes — and it applies just as well to the digit modes.
OPTIONS = (
    GameOption(
        key="length",
        label="Longueur",
        minimum=3,
        maximum=8,
        default=5,
        help="chiffres ou lettres",
    ),
)
