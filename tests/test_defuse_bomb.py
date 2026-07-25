"""The bomb generator.

The one property that matters is that a generated module is **always solvable**
— a bomb with no answer is not hard, it is broken, and it would be found by two
people at minute three of a four-minute fuse. So this brute-forces the whole
generator over a few thousand seeds rather than testing a couple of examples.

`bomb.py` imports no Django, so all of this is plain Python.
"""
from __future__ import annotations

import random

import pytest

from apps.games.defuse import bomb


SEEDS = range(400)


# --- solvability ------------------------------------------------------------
@pytest.mark.parametrize("seed", [0, 1, 7, 42, 99])
def test_a_bomb_has_the_kinds_it_claims(seed):
    modules = bomb.build(3, seed=seed)
    assert [m["type"] for m in modules] == ["wires", "keypad", "display"]
    assert all(m["solved"] is False for m in modules)


def test_every_generated_module_can_be_solved():
    for seed in SEEDS:
        for module in bomb.build(6, seed=seed):
            _solve(module, seed)


def _solve(module, seed):
    """Play the module correctly and assert it opens."""
    answer = module["answer"]
    if module["type"] == "keypad":
        for step, key in enumerate(answer):
            accepted, solved = bomb.check(module, key)
            assert accepted, f"seed {seed}: correct key {key!r} refused at step {step}"
            assert solved == (step == len(answer) - 1)
    else:
        accepted, solved = bomb.check(module, answer)
        assert accepted and solved, f"seed {seed}: {module['type']} refused its own answer"


# --- les fils ---------------------------------------------------------------
def test_the_wire_answer_is_always_a_real_wire():
    for seed in SEEDS:
        module = bomb.make_wires(random.Random(seed))
        wires = module["view"]["wires"]
        assert 0 <= module["answer"] < len(wires)


def test_the_wire_manual_always_ends_in_a_catch_all():
    """Without the last rule some wire combinations would resolve to nothing."""
    for seed in SEEDS:
        module = bomb.make_wires(random.Random(seed))
        rules = module["manual"]["rules"]
        assert rules[-1].startswith("Sinon, coupe le dernier")
        assert module["manual"]["count"] == len(module["view"]["wires"])


def test_cutting_the_wrong_wire_is_a_strike_not_a_solve():
    module = bomb.make_wires(random.Random(3))
    wrong = next(i for i in range(len(module["view"]["wires"])) if i != module["answer"])
    assert bomb.check(module, wrong) == (False, False)


def test_a_wire_index_that_is_not_a_number_is_refused():
    module = bomb.make_wires(random.Random(3))
    assert bomb.check(module, "le rouge") == (False, False)


# --- le clavier -------------------------------------------------------------
def test_the_keypad_shows_exactly_the_keys_it_expects():
    for seed in SEEDS:
        module = bomb.make_keypad(random.Random(seed))
        assert sorted(module["view"]["keys"]) == sorted(module["answer"])
        # And the answer is the column order, which is the manual's whole job.
        column = module["manual"]["column"]
        assert module["answer"] == sorted(module["answer"], key=column.index)


def test_the_shown_order_is_not_simply_the_answer():
    """If display order matched the column, the manual would be pointless.
    Over many seeds at least some must be shuffled away from it."""
    shuffled = 0
    for seed in SEEDS:
        module = bomb.make_keypad(random.Random(seed))
        if module["view"]["keys"] != module["answer"]:
            shuffled += 1
    assert shuffled > len(SEEDS) * 0.5


def test_a_wrong_key_restarts_the_sequence():
    module = bomb.make_keypad(random.Random(4))
    first, second = module["answer"][0], module["answer"][1]
    assert bomb.check(module, first) == (True, False)
    assert module["progress"] == [first]

    wrong = next(k for k in bomb.KEYPAD_SYMBOLS if k not in module["answer"])
    assert bomb.check(module, wrong) == (False, False)
    assert module["progress"] == [], "a mistake must cost the whole sequence"

    assert bomb.check(module, first) == (True, False)
    assert bomb.check(module, second) == (True, False)


# --- l'afficheur ------------------------------------------------------------
def test_the_display_answer_is_always_on_a_button():
    for seed in SEEDS:
        module = bomb.make_display(random.Random(seed))
        assert module["answer"] in module["view"]["buttons"]
        assert len(module["view"]["buttons"]) == 4
        assert len(set(module["view"]["buttons"])) == 4


def test_the_display_never_maps_a_word_to_itself():
    """Otherwise "press what it says" would sometimes be right by accident."""
    for seed in SEEDS:
        module = bomb.make_display(random.Random(seed))
        for row in module["manual"]["table"]:
            assert row["shows"] != row["press"]


def test_the_manual_covers_the_word_on_the_display():
    for seed in SEEDS:
        module = bomb.make_display(random.Random(seed))
        table = {row["shows"]: row["press"] for row in module["manual"]["table"]}
        assert module["view"]["display"] in table
        assert table[module["view"]["display"]] == module["answer"]


def test_an_unknown_module_kind_is_a_programming_error():
    with pytest.raises(ValueError):
        bomb.check({"type": "morse", "answer": None, "progress": []}, "x")
