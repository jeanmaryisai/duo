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
    """Score the copy, two points a case.

    Marked per case of the **original**:

    * right place *and* right colour → **2 points**
    * right place, wrong colour → **1 point** — you found the pixel, not the paint
    * a case you missed → **0**
    * paint where there was nothing → **−1**

    Cases you correctly left empty are worth nothing. Paying for them would
    hand most of the marks to a blank canvas, since the paint budget makes the
    original mostly empty by design.

    The cost of a spill is not decoration: without it, painting every case you
    can afford is the strongest move in the game — a case you cover in the wrong
    colour still banks a point, so a spray would beat a careful copy. One point
    off makes a stray pixel cancel a near miss, which is about what it deserves.

    `score` is the total as a percentage of the best possible, and it is what
    decides the round. Raw points cannot: the two drawings rarely use the same
    number of pixels, so whoever was handed the fuller drawing would have more
    points on the table for the same quality of copy.
    """
    total = len(original)
    ink = [i for i in range(total) if original[i]]
    exact = [i for i in ink if copy[i] == original[i]]
    near = [i for i in ink if copy[i] and copy[i] != original[i]]
    spilled = [i for i in range(total) if copy[i] and not original[i]]

    points = max(0, 2 * len(exact) + len(near) - len(spilled))
    best = 2 * len(ink)
    return {
        "points": points,
        "max": best,
        "score": round(100 * points / best) if best else 0,
        "exact": len(exact),          # 2 points each
        "near": len(near),            # 1 point each
        "missed": len(ink) - len(exact) - len(near),
        "spilled": len(spilled),      # −1 each
        "ink": len(ink),
        # Cases the copier got wrong — the overlay highlights exactly these.
        "wrong": [i for i in range(total) if original[i] != copy[i]],
        # …and the ones worth a single point, drawn differently: right pixel,
        # wrong paint is a near miss, not a mistake.
        "half": near,
    }
