"""Peg counting, isolated so it can be unit-tested on its own.

Two shapes of feedback exist, and they are the same information at different
resolutions:

* **counts** — `(exact, misplaced)`, the classic Mastermind pair.
* **marks** — one verdict *per position*: `exact` / `near` / `absent`. This is
  what a player actually says out loud ("le troisième est bon, le premier est
  dedans mais ailleurs"), so it is what the app records.

Counts are derived from marks, never the other way round: you cannot recover
positions from a pair of numbers.

The same functions serve digits and letters — a secret is a string, and
"quatre chiffres" and "un mot de cinq lettres" are the same game.
"""
from __future__ import annotations

import unicodedata
from collections import Counter

EXACT = "exact"
NEAR = "near"
ABSENT = "absent"
MARKS = (EXACT, NEAR, ABSENT)


def normalize(raw: str) -> str:
    """Fold a typed word to bare uppercase letters: ÉCOLE and ecole are the
    same word, and nobody should lose a round to a missing accent."""
    decomposed = unicodedata.normalize("NFD", str(raw or ""))
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return stripped.strip().upper()


def grade(secret: str, guess: str) -> tuple[int, int]:
    """Returns (exact, misplaced) with correct handling of repeated symbols."""
    if len(secret) != len(guess):
        raise ValueError("Longueurs différentes.")
    exact = sum(1 for a, b in zip(secret, guess, strict=True) if a == b)
    left = Counter(a for a, b in zip(secret, guess, strict=True) if a != b)
    right = Counter(b for a, b in zip(secret, guess, strict=True) if a != b)
    misplaced = sum((left & right).values())
    return exact, misplaced


def grade_marks(secret: str, guess: str) -> list[str]:
    """Per-position verdicts — which symbol is where, not how many.

    Repeats follow the only rule that stays honest: a symbol in the secret can
    justify exactly one mark. Positions that already match consume their symbol
    first, then the leftovers are handed out left to right. So a secret of
    `1123` guessed as `1111` marks the first two `exact` and the rest
    `absent` — there is no third 1 left to be "near".
    """
    if len(secret) != len(guess):
        raise ValueError("Longueurs différentes.")
    marks = [ABSENT] * len(guess)
    pool = Counter()
    for index, (a, b) in enumerate(zip(secret, guess, strict=True)):
        if a == b:
            marks[index] = EXACT
        else:
            pool[a] += 1
    for index, (_secret_symbol, b) in enumerate(zip(secret, guess, strict=True)):
        if marks[index] == EXACT:
            continue
        if pool[b] > 0:
            pool[b] -= 1
            marks[index] = NEAR
    return marks


def counts_from_marks(marks) -> tuple[int, int]:
    """Collapse per-position verdicts back into the Mastermind pair."""
    values = list(marks)
    return values.count(EXACT), values.count(NEAR)


def clean_marks(raw, length: int) -> list[str]:
    """Validate what a player tapped in. Raises ValueError on anything that is
    not exactly `length` known verdicts."""
    values = list(raw or [])
    if len(values) != length:
        raise ValueError("Il faut un verdict par case.")
    for value in values:
        if value not in MARKS:
            raise ValueError(f"Verdict inconnu : {value!r}")
    return values


def is_plausible(length: int, exact: int, misplaced: int) -> bool:
    """Cheap sanity check on numbers a player typed in. Not a verification of
    truth — just a guard against impossible input like 3 exact + 1 misplaced
    on a 4-digit code."""
    if exact < 0 or misplaced < 0:
        return False
    if exact + misplaced > length:
        return False
    if exact == length - 1 and misplaced == 1:
        return False
    return True
