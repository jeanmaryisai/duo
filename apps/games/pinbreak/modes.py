"""Modes are data, not branches.

A mode turns four knobs and nothing else: the alphabet the secret is drawn
from, its length, whether repeats are allowed, and how much of the board stays
on screen. "Quatre chiffres" and "un mot de cinq lettres" are the same engine
with a different alphabet.
"""
from apps.games.core.registry import GameMode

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
        label="Mots — cinq lettres",
        description="Le même jeu, mais chacun cache un mot de cinq lettres. Accents ignorés.",
        config={"alphabet": ALPHABET_LETTERS, "length": 5, "repeats": True,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="mot-court",
        label="Mots — quatre lettres",
        description="Un mot de quatre lettres. Plus court, donc plus vicieux.",
        config={"alphabet": ALPHABET_LETTERS, "length": 4, "repeats": True,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
    GameMode(
        slug="mot-long",
        label="Mots — six lettres",
        description="Six lettres. Là il faut vraiment se parler.",
        config={"alphabet": ALPHABET_LETTERS, "length": 6, "repeats": True,
                "history": HISTORY_FULL, "max_attempts": None},
    ),
)
