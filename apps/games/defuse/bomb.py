"""The bomb generator — pure Python, no Django, no randomness at call time.

Every module is built from a seeded RNG and carries three things:

* `view`   — what the person holding the bomb can see.
* `manual` — what the person holding the manual can read.
* `answer` — what has to be done. Never sent to anybody.

Neither half is enough on its own. That asymmetry *is* the game: one of you
describes, the other translates, and the app refuses to be the third voice.

The hard requirement is that a generated module is always solvable. Every
generator here derives its answer from the same data it hands out, and the wire
rules end in a catch-all, so there is no combination that resolves to "nothing
to do". `tests/test_defuse_bomb.py` brute-forces that over thousands of seeds.
"""
from __future__ import annotations

import random

# --- module 1: les fils -----------------------------------------------------
WIRE_COLORS = ("rouge", "bleu", "vert", "jaune", "noir", "blanc")


def _wire_rules(wires: list[str]) -> list[dict]:
    """The rule table, in order, with each rule's target already resolved.

    Returning the target alongside the text keeps the reader's page and the
    engine's answer derived from one place — they cannot drift apart.
    """
    n = len(wires)
    last = n - 1
    reds = [i for i, c in enumerate(wires) if c == "rouge"]
    greens = [i for i, c in enumerate(wires) if c == "vert"]
    blues = [i for i, c in enumerate(wires) if c == "bleu"]

    return [
        {
            "text": "S'il n'y a aucun fil rouge, coupe le deuxième fil.",
            "holds": not reds,
            "target": 1,
        },
        {
            "text": "Sinon, si le dernier fil est jaune et qu'il y a exactement un fil bleu, "
                    "coupe le premier fil.",
            "holds": wires[last] == "jaune" and len(blues) == 1,
            "target": 0,
        },
        {
            "text": "Sinon, s'il y a plus d'un fil vert, coupe le dernier fil vert.",
            "holds": len(greens) > 1,
            "target": greens[-1] if greens else 0,
        },
        {
            "text": "Sinon, si le premier fil est noir, coupe l'avant-dernier fil.",
            "holds": wires[0] == "noir",
            "target": max(last - 1, 0),
        },
        {
            # The catch-all. Without it a module could have no answer at all.
            "text": "Sinon, coupe le dernier fil.",
            "holds": True,
            "target": last,
        },
    ]


def make_wires(rng: random.Random) -> dict:
    count = rng.randint(4, 6)
    wires = [rng.choice(WIRE_COLORS) for _ in range(count)]
    rules = _wire_rules(wires)
    answer = next(rule["target"] for rule in rules if rule["holds"])
    return {
        "type": "wires",
        "view": {"wires": wires},
        "manual": {"count": count, "rules": [rule["text"] for rule in rules]},
        "answer": answer,
        "solved": False,
        "progress": [],
    }


# --- module 2: le clavier ---------------------------------------------------
KEYPAD_SYMBOLS = ("@", "#", "%", "&", "*", "+", "=", "$")


def make_keypad(rng: random.Random) -> dict:
    """Four keys to press in the order they appear in the manual's column."""
    column = rng.sample(KEYPAD_SYMBOLS, 6)
    chosen = rng.sample(column, 4)
    shown = chosen[:]
    rng.shuffle(shown)
    answer = sorted(chosen, key=column.index)
    return {
        "type": "keypad",
        "view": {"keys": shown},
        "manual": {"column": column},
        "answer": answer,
        "solved": False,
        "progress": [],
    }


# --- module 3: l'afficheur --------------------------------------------------
DISPLAY_WORDS = ("OUI", "NON", "BAS", "FIN", "DUO", "CLE", "MER", "SEL")


def make_display(rng: random.Random) -> dict:
    """The display shows a word; the manual says which word to press for it."""
    words = rng.sample(DISPLAY_WORDS, 6)
    # A rotation is a derangement: no word ever maps to itself, so "just press
    # the same word" is never accidentally right.
    table = {word: words[(index + 1) % len(words)] for index, word in enumerate(words)}
    shown = rng.choice(words)
    answer = table[shown]

    buttons = [answer]
    pool = [w for w in words if w != answer]
    buttons += rng.sample(pool, 3)
    rng.shuffle(buttons)
    return {
        "type": "display",
        "view": {"display": shown, "buttons": buttons},
        "manual": {"table": [{"shows": k, "press": v} for k, v in table.items()]},
        "answer": answer,
        "solved": False,
        "progress": [],
    }


BUILDERS = (make_wires, make_keypad, make_display)
LABELS = {"wires": "Les fils", "keypad": "Le clavier", "display": "L'afficheur"}


def build(count: int, seed: int | None = None) -> list[dict]:
    """`count` modules, cycling through the three kinds so a bomb is varied."""
    rng = random.Random(seed)
    return [BUILDERS[index % len(BUILDERS)](rng) for index in range(count)]


def check(module: dict, value) -> tuple[bool, bool]:
    """Apply one input. Returns `(accepted, solved)`.

    `accepted` False means a strike. A keypad accepts one key at a time and
    keeps the partial sequence in `progress`; the other two are one-shot.
    """
    kind = module["type"]
    if kind == "wires":
        try:
            index = int(value)
        except (TypeError, ValueError):
            return False, False
        ok = index == module["answer"]
        return ok, ok
    if kind == "display":
        ok = str(value) == module["answer"]
        return ok, ok
    if kind == "keypad":
        step = len(module["progress"])
        if str(value) != module["answer"][step]:
            module["progress"] = []          # a wrong key restarts the sequence
            return False, False
        module["progress"].append(str(value))
        return True, len(module["progress"]) == len(module["answer"])
    raise ValueError(f"Module inconnu : {kind!r}")
