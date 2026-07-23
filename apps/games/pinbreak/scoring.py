"""Peg counting, isolated so it can be unit-tested on its own.

Used twice: never during play (the players tell each other the counts out
loud), and once at reveal to check what they typed against the real code.
"""
from __future__ import annotations

from collections import Counter


def grade(secret: str, guess: str) -> tuple[int, int]:
    """Returns (exact, misplaced) with correct handling of repeated digits."""
    if len(secret) != len(guess):
        raise ValueError("Longueurs différentes.")
    exact = sum(1 for a, b in zip(secret, guess) if a == b)
    left = Counter(a for a, b in zip(secret, guess) if a != b)
    right = Counter(b for a, b in zip(secret, guess) if a != b)
    misplaced = sum((left & right).values())
    return exact, misplaced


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
