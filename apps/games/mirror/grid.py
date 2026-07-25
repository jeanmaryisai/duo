"""Grid helpers for Miroir — pure functions over a flat list of ints.

A drawing is `size * size` colour indices, row-major, `0` meaning empty. Kept
apart from the engine so the comparison rules can be tested without a Match.
"""
from __future__ import annotations


class GridError(ValueError):
    """The cells a client sent are not a drawing of the expected shape."""


def blank(size: int) -> list[int]:
    return [0] * (size * size)


def clean(raw, size: int, colors: int) -> list[int]:
    """Validate and normalise what a client sent."""
    if not isinstance(raw, (list, tuple)):
        raise GridError("Dessin illisible.")
    if len(raw) != size * size:
        raise GridError(f"Le dessin doit faire {size}×{size} cases.")
    cells = []
    for value in raw:
        if isinstance(value, bool) or not isinstance(value, int):
            raise GridError("Une case doit être un numéro de couleur.")
        if not 0 <= value <= colors:
            raise GridError("Couleur inconnue.")
        cells.append(value)
    return cells


def filled(cells) -> int:
    return sum(1 for value in cells if value)


def compare(original, copy) -> dict:
    """How close the copy is.

    Two numbers, because they answer different questions. `score` is the plain
    "how many cases match" — it is what decides the round, and it counts the
    empty ones you correctly left empty. `shape` looks only at the cases that
    are filled in either drawing, so a mostly-blank canvas cannot score 90%
    just by being blank in the right places.
    """
    total = len(original)
    same = sum(1 for a, b in zip(original, copy) if a == b)
    marked = [i for i in range(total) if original[i] or copy[i]]
    shape_same = sum(1 for i in marked if original[i] == copy[i])
    return {
        "score": round(100 * same / total) if total else 0,
        "shape": round(100 * shape_same / len(marked)) if marked else 100,
        "same": same,
        "total": total,
        # Cases the copier got wrong — the overlay highlights exactly these.
        "wrong": [i for i in range(total) if original[i] != copy[i]],
    }
