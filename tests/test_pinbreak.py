import pytest

from apps.games.pinbreak.scoring import grade, is_plausible


@pytest.mark.parametrize(
    "secret,guess,expected",
    [
        ("1234", "1234", (4, 0)),
        ("1234", "4321", (0, 4)),
        ("1122", "2211", (0, 4)),
        ("1122", "1212", (2, 2)),
        ("1111", "1234", (1, 0)),
        ("1234", "5678", (0, 0)),
    ],
)
def test_grade_handles_repeats(secret, guess, expected):
    assert grade(secret, guess) == expected


def test_impossible_feedback_is_refused():
    assert is_plausible(4, 3, 1) is False   # three right, one misplaced cannot happen
    assert is_plausible(4, 3, 2) is False
    assert is_plausible(4, 2, 2) is True
